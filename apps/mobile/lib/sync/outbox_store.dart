import 'package:sqflite_common/sqlite_api.dart';

import 'outbox_operation.dart';
import 'platform_database.dart';
import 'local_project_snapshot.dart';

class OutboxStore {
  OutboxStore(this._database);

  final Database _database;

  static Future<OutboxStore> open() async {
    final database = await openPlatformOutboxDatabase();
    final store = OutboxStore(database);
    await store.initialize();
    return store;
  }

  Future<void> initialize() async {
    await _database.execute('''
      CREATE TABLE IF NOT EXISTS sync_outbox (
        operation_id TEXT PRIMARY KEY,
        owner_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        base_version INTEGER NOT NULL CHECK (base_version > 0),
        changes_json TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        last_error TEXT
      )
    ''');
    await _database.execute('''
      CREATE INDEX IF NOT EXISTS ix_sync_outbox_owner_created
      ON sync_outbox(owner_id, created_at, operation_id)
    ''');
    await _database.execute('''
      CREATE TABLE IF NOT EXISTS local_projects (
        owner_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        title TEXT NOT NULL,
        server_version INTEGER NOT NULL CHECK (server_version > 0),
        updated_at INTEGER NOT NULL,
        PRIMARY KEY (owner_id, project_id)
      )
    ''');
    await _database.execute('''
      CREATE TABLE IF NOT EXISTS sync_cursors (
        owner_id TEXT PRIMARY KEY,
        cursor INTEGER NOT NULL CHECK (cursor >= 0)
      )
    ''');
  }

  Future<void> cacheProjectIfAbsent(LocalProjectSnapshot project) async {
    await _database.insert(
      'local_projects',
      project.toRow(),
      conflictAlgorithm: ConflictAlgorithm.ignore,
    );
  }

  Future<LocalProjectSnapshot?> projectForOwner(
    String ownerId,
    String projectId,
  ) async {
    final rows = await _database.query(
      'local_projects',
      where: 'owner_id = ? AND project_id = ?',
      whereArgs: [ownerId, projectId],
      limit: 1,
    );
    return rows.isEmpty ? null : LocalProjectSnapshot.fromRow(rows.single);
  }

  Future<OutboxOperation> editProjectOffline({
    required String ownerId,
    required String projectId,
    required String operationId,
    required String title,
    required DateTime createdAt,
  }) async {
    return _database.transaction((transaction) async {
      final existing = await transaction.query(
        'sync_outbox',
        where: 'operation_id = ?',
        whereArgs: [operationId],
        limit: 1,
      );
      if (existing.isNotEmpty) {
        final saved = OutboxOperation.fromRow(existing.single);
        if (saved.ownerId != ownerId ||
            saved.projectId != projectId ||
            saved.changes['title'] != title) {
          throw StateError('Operation ID was reused with a different payload.');
        }
        return saved;
      }

      final projects = await transaction.query(
        'local_projects',
        where: 'owner_id = ? AND project_id = ?',
        whereArgs: [ownerId, projectId],
        limit: 1,
      );
      if (projects.isEmpty) {
        throw StateError('Project must be cached before it can be edited offline.');
      }
      final project = LocalProjectSnapshot.fromRow(projects.single);
      final countRows = await transaction.rawQuery(
        'SELECT COUNT(*) AS pending_count FROM sync_outbox '
        'WHERE owner_id = ? AND project_id = ?',
        [ownerId, projectId],
      );
      final pendingCount = countRows.isEmpty
          ? 0
          : countRows.single['pending_count']! as int;
      final operation = OutboxOperation(
        operationId: operationId,
        ownerId: ownerId,
        projectId: projectId,
        baseVersion: project.serverVersion + pendingCount,
        changes: {'title': title},
        createdAt: createdAt,
      );

      await transaction.update(
        'local_projects',
        {
          'title': title,
          'updated_at': createdAt.toUtc().millisecondsSinceEpoch,
        },
        where: 'owner_id = ? AND project_id = ?',
        whereArgs: [ownerId, projectId],
      );
      await transaction.insert('sync_outbox', operation.toRow());
      return operation;
    });
  }

  Future<void> enqueue(OutboxOperation operation) async {
    await _database.transaction((transaction) async {
      final existing = await transaction.query(
        'sync_outbox',
        where: 'operation_id = ?',
        whereArgs: [operation.operationId],
        limit: 1,
      );
      if (existing.isNotEmpty) {
        final saved = OutboxOperation.fromRow(existing.single);
        if (saved.ownerId != operation.ownerId ||
            saved.projectId != operation.projectId ||
            saved.baseVersion != operation.baseVersion ||
            saved.encodedChanges != operation.encodedChanges) {
          throw StateError('Operation ID was reused with a different payload.');
        }
        return;
      }
      await transaction.insert('sync_outbox', operation.toRow());
    });
  }

  Future<List<OutboxOperation>> pendingForOwner(String ownerId) async {
    final rows = await _database.query(
      'sync_outbox',
      where: 'owner_id = ?',
      whereArgs: [ownerId],
      orderBy: 'rowid ASC',
    );
    return rows.map(OutboxOperation.fromRow).toList(growable: false);
  }

  Future<void> recordAttempt(
    String operationId, {
    required String error,
  }) async {
    await _database.rawUpdate(
      'UPDATE sync_outbox SET attempts = attempts + 1, last_error = ? '
      'WHERE operation_id = ?',
      [error, operationId],
    );
  }

  Future<void> acknowledge(
    String operationId, {
    int? projectVersion,
  }) async {
    await _database.transaction((transaction) async {
      final rows = await transaction.query(
        'sync_outbox',
        where: 'operation_id = ?',
        whereArgs: [operationId],
        limit: 1,
      );
      if (rows.isNotEmpty && projectVersion != null) {
        final operation = OutboxOperation.fromRow(rows.single);
        await transaction.rawUpdate(
          'UPDATE local_projects SET server_version = '
          'MAX(server_version, ?) WHERE owner_id = ? AND project_id = ?',
          [projectVersion, operation.ownerId, operation.projectId],
        );
      }
      await transaction.delete(
        'sync_outbox',
        where: 'operation_id = ?',
        whereArgs: [operationId],
      );
    });
  }

  Future<int> cursorForOwner(String ownerId) async {
    final rows = await _database.query(
      'sync_cursors',
      columns: ['cursor'],
      where: 'owner_id = ?',
      whereArgs: [ownerId],
      limit: 1,
    );
    return rows.isEmpty ? 0 : rows.single['cursor']! as int;
  }

  Future<void> saveCursor(String ownerId, int cursor) async {
    if (cursor < 0) {
      throw ArgumentError.value(cursor, 'cursor', 'Must not be negative.');
    }
    await _database.rawInsert(
      'INSERT INTO sync_cursors(owner_id, cursor) VALUES(?, ?) '
      'ON CONFLICT(owner_id) DO UPDATE SET cursor = '
      'MAX(sync_cursors.cursor, excluded.cursor)',
      [ownerId, cursor],
    );
  }

  Future<void> close() => _database.close();
}
