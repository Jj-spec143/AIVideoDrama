import 'package:sqflite/sqflite.dart';

import 'outbox_operation.dart';
import 'platform_database.dart';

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
      CREATE TABLE IF NOT EXISTS sync_cursors (
        owner_id TEXT PRIMARY KEY,
        cursor INTEGER NOT NULL CHECK (cursor >= 0)
      )
    ''');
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
      orderBy: 'created_at ASC, operation_id ASC',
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

  Future<void> acknowledge(String operationId) async {
    await _database.delete(
      'sync_outbox',
      where: 'operation_id = ?',
      whereArgs: [operationId],
    );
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
