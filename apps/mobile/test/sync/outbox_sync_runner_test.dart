import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'package:ai_video_drama/sync/outbox_operation.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';
import 'package:ai_video_drama/sync/outbox_sync_runner.dart';
import 'package:ai_video_drama/sync/sync_transport.dart';

class FakeSyncTransport implements SyncTransport {
  final List<String> sent = [];
  final Set<String> conflicts = {};
  final Set<String> failures = {};

  @override
  Future<int> sendOperation({
    required String projectId,
    required String operationId,
    required int baseVersion,
    required Map<String, Object?> changes,
  }) async {
    sent.add(operationId);
    if (conflicts.contains(operationId)) {
      throw const SyncConflictException({
        'detail': {'code': 'project_version_conflict'},
      });
    }
    if (failures.contains(operationId)) {
      throw StateError('network unavailable');
    }
    return baseVersion + 1;
  }
}

void main() {
  late OutboxStore store;

  setUpAll(sqfliteFfiInit);

  setUp(() async {
    final database = await databaseFactoryFfi.openDatabase(inMemoryDatabasePath);
    store = OutboxStore(database);
    await store.initialize();
  });

  tearDown(() => store.close());

  OutboxOperation operation(String id, {String project = 'project-1'}) {
    return OutboxOperation(
      operationId: id,
      ownerId: 'user-1',
      projectId: project,
      baseVersion: 1,
      changes: {'title': id},
      createdAt: DateTime.utc(2026, 12, 12),
    );
  }

  test('acknowledges successful writes and retains version conflicts', () async {
    await store.enqueue(operation('success'));
    await store.enqueue(operation('conflict'));
    await store.enqueue(operation('blocked-after-conflict'));

    final transport = FakeSyncTransport()
      ..conflicts.add('conflict');
    final result = await OutboxSyncRunner(
      store: store,
      transport: transport,
    ).runOnce('user-1');

    expect(result.acknowledged, 1);
    expect(result.conflicts, 1);
    expect(result.failed, 0);
    expect(transport.sent, ['success', 'conflict']);

    final remaining = await store.pendingForOwner('user-1');
    expect(remaining.map((item) => item.operationId),
        ['conflict', 'blocked-after-conflict']);
    expect(remaining.first.attempts, 1);
  });

  test('retains transient failures for a later retry', () async {
    await store.enqueue(operation('retry-me'));
    final transport = FakeSyncTransport()..failures.add('retry-me');

    final first = await OutboxSyncRunner(
      store: store,
      transport: transport,
    ).runOnce('user-1');
    expect(first.failed, 1);
    expect(await store.pendingForOwner('user-1'), hasLength(1));

    transport.failures.clear();
    final second = await OutboxSyncRunner(
      store: store,
      transport: transport,
    ).runOnce('user-1');
    expect(second.acknowledged, 1);
    expect(await store.pendingForOwner('user-1'), isEmpty);
  });
}
