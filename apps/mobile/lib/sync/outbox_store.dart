import 'dart:convert';

import 'package:sqflite_common/sqlite_api.dart';

import 'outbox_operation.dart';
import 'platform_database.dart';
import 'local_project_snapshot.dart';
import 'project_change.dart';
import 'project_workspace_dependencies.dart';

class OutboxStore implements ProjectWorkspaceOutbox {
  OutboxStore(this._database);

  final Database _database;

  static Future<OutboxStore> open({DatabaseFactory? databaseFactory}) async {
    final database = await openPlatformOutboxDatabase(
      databaseFactory: databaseFactory,
    );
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
        premise TEXT,
        genre TEXT,
        status TEXT NOT NULL DEFAULT 'draft',
        server_version INTEGER NOT NULL CHECK (server_version > 0),
        updated_at INTEGER NOT NULL,
        PRIMARY KEY (owner_id, project_id)
      )
    ''');
    await _ensureProjectColumn('premise', 'TEXT');
    await _ensureProjectColumn('genre', 'TEXT');
    await _ensureProjectColumn('status', "TEXT NOT NULL DEFAULT 'draft'");
    await _database.execute('''
      CREATE TABLE IF NOT EXISTS sync_cursors (
        owner_id TEXT PRIMARY KEY,
        cursor INTEGER NOT NULL CHECK (cursor >= 0)
      )
    ''');
  }

  Future<void> _ensureProjectColumn(String name, String definition) async {
    final columns = await _database.rawQuery('PRAGMA table_info(local_projects)');
    if (!columns.any((column) => column['name'] == name)) {
      await _database.execute('ALTER TABLE local_projects ADD COLUMN $name $definition');
    }
  }

  Future<List<LocalProjectSnapshot>> projectsForOwner(String ownerId) async {
    final rows = await _database.query(
      'local_projects',
      where: 'owner_id = ?',
      whereArgs: [ownerId],
      orderBy: 'updated_at DESC, project_id ASC',
    );
    return rows.map(LocalProjectSnapshot.fromRow).toList(growable: false);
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
      final previousOperations = await transaction.query(
        'sync_outbox',
        columns: ['base_version'],
        where: 'owner_id = ? AND project_id = ?',
        whereArgs: [ownerId, projectId],
        orderBy: 'rowid DESC',
        limit: 1,
      );
      final baseVersion = previousOperations.isEmpty
          ? project.serverVersion
          : (previousOperations.single['base_version']! as int) + 1;
      final operation = OutboxOperation(
        operationId: operationId,
        ownerId: ownerId,
        projectId: projectId,
        baseVersion: baseVersion,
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

  @override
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

  /// Resolves the first queued conflict against a freshly fetched server snapshot.
  /// Keeping local changes rebases the full project queue; keeping server state
  /// discards only the conflicting operation and rebases later dependent edits.
  Future<void> resolveProjectConflict({
    required String ownerId,
    required String projectId,
    required LocalProjectSnapshot serverProject,
    required bool keepLocalChanges,
  }) async {
    if (serverProject.ownerId != ownerId ||
        serverProject.projectId != projectId ||
        serverProject.serverVersion < 1) {
      throw ArgumentError('Server snapshot does not match the conflict owner/project.');
    }
    await _database.transaction((transaction) async {
      final cachedProjectRows = await transaction.query(
        'local_projects',
        where: 'owner_id = ? AND project_id = ?',
        whereArgs: [ownerId, projectId],
        limit: 1,
      );
      if (cachedProjectRows.isEmpty) {
        throw StateError('Project must be cached before its conflict can be resolved.');
      }
      final queuedRows = await transaction.query(
        'sync_outbox',
        where: 'owner_id = ? AND project_id = ?',
        whereArgs: [ownerId, projectId],
        orderBy: 'rowid ASC',
      );
      if (queuedRows.isEmpty) {
        throw StateError('There is no pending operation to resolve.');
      }
      if (!keepLocalChanges) {
        await transaction.delete(
          'sync_outbox',
          where: 'operation_id = ? AND owner_id = ?',
          whereArgs: [queuedRows.first['operation_id'], ownerId],
        );
      }

      final remainingRows = await transaction.query(
        'sync_outbox',
        where: 'owner_id = ? AND project_id = ?',
        whereArgs: [ownerId, projectId],
        orderBy: 'rowid ASC',
      );
      var nextVersion = serverProject.serverVersion;
      var localTitle = serverProject.title;
      var localPremise = serverProject.premise;
      var localGenre = serverProject.genre;
      var localStatus = serverProject.status;
      for (final row in remainingRows) {
        final operation = OutboxOperation.fromRow(row);
        await transaction.update(
          'sync_outbox',
          {'base_version': nextVersion, 'attempts': 0, 'last_error': null},
          where: 'operation_id = ? AND owner_id = ?',
          whereArgs: [operation.operationId, ownerId],
        );
        nextVersion++;
        for (final entry in operation.changes.entries) {
          switch (entry.key) {
            case 'title':
              if (entry.value is! String || (entry.value as String).isEmpty) {
                throw const FormatException('Pending project title is invalid.');
              }
              localTitle = entry.value! as String;
            case 'premise':
              localPremise = _nullableString(operation.changes, 'premise');
            case 'genre':
              localGenre = _nullableString(operation.changes, 'genre');
            case 'status':
              if (entry.value is! String) {
                throw const FormatException('Pending project status is invalid.');
              }
              localStatus = entry.value! as String;
            default:
              throw FormatException('Unsupported pending project field: ${entry.key}');
          }
        }
      }
      await transaction.update(
        'local_projects',
        {
          'title': localTitle,
          'premise': localPremise,
          'genre': localGenre,
          'status': localStatus,
          'server_version': serverProject.serverVersion,
          'updated_at': serverProject.updatedAt.toUtc().millisecondsSinceEpoch,
        },
        where: 'owner_id = ? AND project_id = ?',
        whereArgs: [ownerId, projectId],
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

  Future<void> applyChangePage({
    required String ownerId,
    required int afterCursor,
    required ProjectChangesPage page,
  }) async {
    if (afterCursor < 0 || page.nextCursor < afterCursor) {
      throw ArgumentError('Sync page cursor moved backwards.');
    }
    var previousCursor = afterCursor;
    for (final change in page.changes) {
      if (change.cursor <= previousCursor ||
          change.cursor > page.nextCursor ||
          change.projectVersion != change.baseVersion + 1) {
        throw const FormatException('Sync page contains invalid event ordering or versions.');
      }
      if (change.eventType != 'project.created' &&
          change.eventType != 'project.updated' &&
          change.eventType != 'project.archived') {
        throw FormatException('Unsupported project event: ${change.eventType}');
      }
      previousCursor = change.cursor;
    }

    await _database.transaction((transaction) async {
      final savedCursorRows = await transaction.query(
        'sync_cursors',
        columns: ['cursor'],
        where: 'owner_id = ?',
        whereArgs: [ownerId],
        limit: 1,
      );
      final savedCursor = savedCursorRows.isEmpty
          ? 0
          : savedCursorRows.single['cursor']! as int;
      if (savedCursor != afterCursor) {
        throw StateError('Sync cursor changed while the page was being fetched.');
      }

      for (final change in page.changes) {
        final projectRows = await transaction.query(
          'local_projects',
          where: 'owner_id = ? AND project_id = ?',
          whereArgs: [ownerId, change.projectId],
          limit: 1,
        );
        if (projectRows.isEmpty) {
          if (change.eventType != 'project.created') {
            throw StateError(
              'Cannot apply ${change.eventType} for uncached project ${change.projectId}.',
            );
          }
          final title = change.changes['title'];
          if (title is! String || title.isEmpty) {
            throw const FormatException('Project-created event has no valid title.');
          }
          await transaction.insert(
            'local_projects',
            LocalProjectSnapshot(
              ownerId: ownerId,
              projectId: change.projectId,
              title: title,
              premise: _nullableString(change.changes, 'premise'),
              genre: _nullableString(change.changes, 'genre'),
              status: _stringValue(change.changes, 'status') ?? 'draft',
              serverVersion: change.projectVersion,
              updatedAt: change.createdAt,
            ).toRow(),
          );
          continue;
        }

        final current = LocalProjectSnapshot.fromRow(projectRows.single);
        if (change.projectVersion <= current.serverVersion) {
          continue;
        }

        final pendingRows = await transaction.query(
          'sync_outbox',
          columns: ['changes_json'],
          where: 'owner_id = ? AND project_id = ?',
          whereArgs: [ownerId, change.projectId],
        );
        final locallyEditedFields = <String>{};
        for (final row in pendingRows) {
          final encodedChanges = row['changes_json']! as String;
          final decodedChanges = jsonDecode(encodedChanges) as Map;
          locallyEditedFields.addAll(decodedChanges.keys.cast<String>());
        }

        final updates = <String, Object?>{
          'server_version': change.projectVersion,
          'updated_at': change.createdAt.toUtc().millisecondsSinceEpoch,
        };
        for (final entry in change.changes.entries) {
          if (locallyEditedFields.contains(entry.key)) {
            continue;
          }
          switch (entry.key) {
            case 'title':
              if (entry.value is! String || (entry.value as String).isEmpty) {
                throw const FormatException('Project title change is invalid.');
              }
              updates['title'] = entry.value;
            case 'premise':
              updates['premise'] = _nullableString(change.changes, 'premise');
            case 'genre':
              updates['genre'] = _nullableString(change.changes, 'genre');
            case 'status':
              if (entry.value is! String) {
                throw const FormatException('Project status change is invalid.');
              }
              updates['status'] = entry.value;
            default:
              throw FormatException('Unsupported project field: ${entry.key}');
          }
        }
        await transaction.update(
          'local_projects',
          updates,
          where: 'owner_id = ? AND project_id = ?',
          whereArgs: [ownerId, change.projectId],
        );
      }

      await transaction.rawInsert(
        'INSERT INTO sync_cursors(owner_id, cursor) VALUES(?, ?) '
        'ON CONFLICT(owner_id) DO UPDATE SET cursor = excluded.cursor',
        [ownerId, page.nextCursor],
      );
    });
  }

  String? _nullableString(Map<String, Object?> values, String key) {
    final value = values[key];
    if (value != null && value is! String) {
      throw FormatException('Project field "$key" must be a string or null.');
    }
    return value as String?;
  }

  String? _stringValue(Map<String, Object?> values, String key) {
    final value = values[key];
    if (value == null) return null;
    if (value is! String) {
      throw FormatException('Project field "$key" must be a string.');
    }
    return value;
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
