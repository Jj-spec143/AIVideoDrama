import 'dart:convert';

import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

class PendingProjectOperation {
  const PendingProjectOperation({
    required this.operationId,
    required this.projectId,
    required this.baseVersion,
    required this.changes,
    required this.status,
    this.serverSnapshot,
  });

  final String operationId;
  final String projectId;
  final int baseVersion;
  final Map<String, Object?> changes;
  final String status;
  final Map<String, Object?>? serverSnapshot;

  Map<String, Object?> toRequestJson() => {
        'operation_id': operationId,
        'project_id': projectId,
        'base_version': baseVersion,
        ...changes,
      };

  factory PendingProjectOperation.fromRow(Map<String, Object?> row) {
    return PendingProjectOperation(
      operationId: row['operation_id']! as String,
      projectId: row['project_id']! as String,
      baseVersion: row['base_version']! as int,
      changes: Map<String, Object?>.from(
        jsonDecode(row['payload']! as String) as Map<String, dynamic>,
      ),
      status: row['status']! as String,
      serverSnapshot: row['server_snapshot'] == null
          ? null
          : Map<String, Object?>.from(
              jsonDecode(row['server_snapshot']! as String) as Map<String, dynamic>,
            ),
    );
  }
}

class OfflineProjectStore {
  OfflineProjectStore._(this._database);

  static const _uuid = Uuid();
  static const _cursorKey = 'project_changes_cursor';

  final Database _database;

  static Future<OfflineProjectStore> open({
    String? databasePath,
    DatabaseFactory? factory,
  }) async {
    final selectedFactory = factory ?? databaseFactory;
    final path = databasePath ??
        p.join(await getDatabasesPath(), 'ai_drama_offline.sqlite');
    final database = await selectedFactory.openDatabase(
      path,
      options: OpenDatabaseOptions(
        version: 1,
        onCreate: (db, version) async {
          await db.execute('''
            CREATE TABLE projects (
              id TEXT PRIMARY KEY,
              title TEXT NOT NULL,
              premise TEXT,
              genre TEXT,
              status TEXT NOT NULL,
              server_version INTEGER NOT NULL,
              local_revision INTEGER NOT NULL DEFAULT 0
            )
          ''');
          await db.execute('''
            CREATE TABLE project_outbox (
              operation_id TEXT PRIMARY KEY,
              project_id TEXT NOT NULL,
              base_version INTEGER NOT NULL,
              payload TEXT NOT NULL,
              status TEXT NOT NULL,
              server_snapshot TEXT,
              created_at TEXT NOT NULL,
              FOREIGN KEY(project_id) REFERENCES projects(id)
            )
          ''');
          await db.execute('''
            CREATE INDEX ix_project_outbox_project_status
            ON project_outbox(project_id, status, created_at)
          ''');
          await db.execute('''
            CREATE TABLE sync_state (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL
            )
          ''');
        },
      ),
    );
    return OfflineProjectStore._(database);
  }

  Future<void> cacheProject({
    required String id,
    required String title,
    String? premise,
    String? genre,
    String status = 'draft',
    required int serverVersion,
  }) async {
    await _database.transaction((transaction) async {
      final pending = await transaction.query(
        'project_outbox',
        columns: ['operation_id'],
        where: 'project_id = ?',
        whereArgs: [id],
        limit: 1,
      );
      if (pending.isNotEmpty) {
        return;
      }
      final existing = await transaction.query(
        'projects',
        columns: ['server_version'],
        where: 'id = ?',
        whereArgs: [id],
        limit: 1,
      );
      if (existing.isNotEmpty &&
          (existing.first['server_version']! as int) > serverVersion) {
        return;
      }
      await transaction.insert(
        'projects',
        {
          'id': id,
          'title': title,
          'premise': premise,
          'genre': genre,
          'status': status,
          'server_version': serverVersion,
          'local_revision': 0,
        },
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    });
  }

  Future<Map<String, Object?>?> getProject(String projectId) async {
    final rows = await _database.query(
      'projects',
      where: 'id = ?',
      whereArgs: [projectId],
      limit: 1,
    );
    return rows.isEmpty ? null : rows.first;
  }

  Future<String> queueProjectEdit({
    required String projectId,
    required Map<String, Object?> changes,
  }) async {
    const allowedFields = {'title', 'premise', 'genre'};
    if (changes.isEmpty || changes.keys.any((key) => !allowedFields.contains(key))) {
      throw ArgumentError('Provide one or more supported project fields');
    }
    if (changes.containsKey('title') && changes['title'] == null) {
      throw ArgumentError.value(changes['title'], 'title', 'cannot be null');
    }

    return _database.transaction((transaction) async {
      final rows = await transaction.query(
        'projects',
        where: 'id = ?',
        whereArgs: [projectId],
        limit: 1,
      );
      if (rows.isEmpty) {
        throw StateError('Project is not cached locally: $projectId');
      }

      final conflictRows = await transaction.query(
        'project_outbox',
        columns: ['operation_id'],
        where: 'project_id = ? AND status = ?',
        whereArgs: [projectId, 'conflict'],
        limit: 1,
      );
      if (conflictRows.isNotEmpty) {
        throw StateError('Resolve the existing project conflict before editing again');
      }

      final pendingCountRows = await transaction.rawQuery(
        'SELECT COUNT(*) AS pending_count FROM project_outbox '
        'WHERE project_id = ? AND status = ?',
        [projectId, 'pending'],
      );
      final pendingCount = pendingCountRows.first['pending_count']! as int;
      final project = rows.first;
      final baseVersion = (project['server_version']! as int) + pendingCount;
      final localRevision = (project['local_revision']! as int) + 1;
      final operationId = _uuid.v4();

      await transaction.update(
        'projects',
        {...changes, 'local_revision': localRevision},
        where: 'id = ?',
        whereArgs: [projectId],
      );
      await transaction.insert('project_outbox', {
        'operation_id': operationId,
        'project_id': projectId,
        'base_version': baseVersion,
        'payload': jsonEncode(changes),
        'status': 'pending',
        'server_snapshot': null,
        'created_at': DateTime.now().toUtc().toIso8601String(),
      });
      return operationId;
    });
  }

  Future<List<PendingProjectOperation>> pendingOperations() async {
    final rows = await _database.query(
      'project_outbox',
      where: 'status = ?',
      whereArgs: ['pending'],
      orderBy: 'created_at, operation_id',
    );
    return rows.map(PendingProjectOperation.fromRow).toList(growable: false);
  }

  Future<List<PendingProjectOperation>> conflictedOperations() async {
    final rows = await _database.query(
      'project_outbox',
      where: 'status = ?',
      whereArgs: ['conflict'],
      orderBy: 'created_at, operation_id',
    );
    return rows.map(PendingProjectOperation.fromRow).toList(growable: false);
  }

  Future<void> acknowledgeOperation({
    required String operationId,
    required int appliedVersion,
  }) async {
    await _database.transaction((transaction) async {
      final rows = await transaction.query(
        'project_outbox',
        columns: ['project_id'],
        where: 'operation_id = ?',
        whereArgs: [operationId],
        limit: 1,
      );
      if (rows.isEmpty) {
        return;
      }
      final projectId = rows.first['project_id']! as String;
      await transaction.rawUpdate(
        'UPDATE projects SET server_version = '
        'CASE WHEN server_version < ? THEN ? ELSE server_version END '
        'WHERE id = ?',
        [appliedVersion, appliedVersion, projectId],
      );
      await transaction.delete(
        'project_outbox',
        where: 'operation_id = ?',
        whereArgs: [operationId],
      );
    });
  }

  Future<void> markConflict({
    required String operationId,
    required Map<String, Object?> serverSnapshot,
  }) async {
    await _database.update(
      'project_outbox',
      {
        'status': 'conflict',
        'server_snapshot': jsonEncode(serverSnapshot),
      },
      where: 'operation_id = ?',
      whereArgs: [operationId],
    );
  }

  Future<bool> applyServerSnapshot(Map<String, Object?> snapshot) async {
    final projectId = snapshot['id']! as String;
    return _database.transaction((transaction) async {
      final pending = await transaction.query(
        'project_outbox',
        columns: ['operation_id'],
        where: 'project_id = ?',
        whereArgs: [projectId],
        limit: 1,
      );
      if (pending.isNotEmpty) {
        return false;
      }
      final existing = await transaction.query(
        'projects',
        columns: ['server_version'],
        where: 'id = ?',
        whereArgs: [projectId],
        limit: 1,
      );
      if (existing.isNotEmpty &&
          (existing.first['server_version']! as int) >
              (snapshot['version']! as int)) {
        return true;
      }
      await transaction.insert(
        'projects',
        {
          'id': projectId,
          'title': snapshot['title'],
          'premise': snapshot['premise'],
          'genre': snapshot['genre'],
          'status': snapshot['status'] ?? 'draft',
          'server_version': snapshot['version'],
          'local_revision': 0,
        },
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
      return true;
    });
  }

  Future<int> getCursor() async {
    final rows = await _database.query(
      'sync_state',
      columns: ['value'],
      where: 'key = ?',
      whereArgs: [_cursorKey],
      limit: 1,
    );
    return rows.isEmpty ? 0 : int.parse(rows.first['value']! as String);
  }

  Future<void> setCursor(int cursor) async {
    if (cursor < 0) {
      throw ArgumentError.value(cursor, 'cursor', 'must not be negative');
    }
    await _database.transaction((transaction) async {
      final rows = await transaction.query(
        'sync_state',
        columns: ['value'],
        where: 'key = ?',
        whereArgs: [_cursorKey],
        limit: 1,
      );
      final current = rows.isEmpty ? 0 : int.parse(rows.first['value']! as String);
      if (cursor < current) {
        throw StateError('Sync cursor cannot move backwards');
      }
      await transaction.insert(
        'sync_state',
        {'key': _cursorKey, 'value': cursor.toString()},
        conflictAlgorithm: ConflictAlgorithm.replace,
      );
    });
  }

  Future<void> close() => _database.close();
}
