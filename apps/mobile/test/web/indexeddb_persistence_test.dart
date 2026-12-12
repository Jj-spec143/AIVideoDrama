@TestOn('browser')
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:test_api/test_api.dart' show TestOn;
import 'package:sqflite_common_ffi_web/sqflite_ffi_web.dart';

import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';
import 'package:ai_video_drama/sync/outbox_sync_runner.dart';
import 'package:ai_video_drama/sync/sync_transport.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('IndexedDB-backed project, outbox, cursor and owner partition survive reopen',
      () async {
    // Use isolated keys because the browser database intentionally survives
    // test runs on the same origin.
    final ownerA = 'browser-owner-a-${DateTime.now().microsecondsSinceEpoch}';
    final ownerB = '$ownerA-b';
    const projectId = 'indexeddb-reopen-project';
    final now = DateTime.now().toUtc();

    final firstSession = await OutboxStore.open(factoryOverride: databaseFactoryFfiWebNoWebWorker);
    await firstSession.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: ownerA,
        projectId: projectId,
        title: 'Before offline edit',
        serverVersion: 4,
        updatedAt: now,
      ),
    );
    await firstSession.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: ownerB,
        projectId: projectId,
        title: 'Other account project',
        serverVersion: 2,
        updatedAt: now,
      ),
    );
    final operation = await firstSession.editProjectOffline(
      ownerId: ownerA,
      projectId: projectId,
      operationId: '$ownerA-edit-1',
      title: 'Edited while offline',
      createdAt: now,
    );
    await firstSession.saveCursor(ownerA, 27);
    await firstSession.close();

    // Reopening the named web database exercises its IndexedDB-backed image,
    // not an in-memory SQLite database.
    final restoredSession = await OutboxStore.open(factoryOverride: databaseFactoryFfiWebNoWebWorker);
    addTearDown(restoredSession.close);

    final restoredProject =
        await restoredSession.projectForOwner(ownerA, projectId);
    expect(restoredProject, isNotNull);
    expect(restoredProject!.title, 'Edited while offline');
    expect(restoredProject.serverVersion, 4);

    final pending = await restoredSession.pendingForOwner(ownerA);
    expect(pending, hasLength(1));
    expect(pending.single.operationId, operation.operationId);
    expect(pending.single.baseVersion, 4);
    expect(pending.single.changes['title'], 'Edited while offline');
    expect(await restoredSession.cursorForOwner(ownerA), 27);

    expect(await restoredSession.projectsForOwner(ownerB), hasLength(1));
    expect(await restoredSession.pendingForOwner(ownerB), isEmpty);
  });
  test('browser outbox retains a failed sync write for retry', () async {
    final owner = 'browser-retry-${DateTime.now().microsecondsSinceEpoch}';
    const projectId = 'retry-project';
    final now = DateTime.now().toUtc();
    final store = await OutboxStore.open(factoryOverride: databaseFactoryFfiWebNoWebWorker);
    addTearDown(store.close);
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: owner,
        projectId: projectId,
        title: 'Before retry',
        serverVersion: 1,
        updatedAt: now,
      ),
    );
    await store.editProjectOffline(
      ownerId: owner,
      projectId: projectId,
      operationId: '$owner-op',
      title: 'Pending browser edit',
      createdAt: now,
    );

    final transport = _RetryTransport()..fail = true;
    final runner = OutboxSyncRunner(store: store, transport: transport);
    final failed = await runner.runOnce(owner);
    expect(failed.failed, 1);
    expect(await store.pendingForOwner(owner), hasLength(1));

    transport.fail = false;
    final retried = await runner.runOnce(owner);
    expect(retried.acknowledged, 1);
    expect(await store.pendingForOwner(owner), isEmpty);
    expect(transport.attempts, 2);
  });
}

class _RetryTransport implements SyncTransport {
  bool fail = false;
  int attempts = 0;

  @override
  Future<int> sendOperation({
    required String projectId,
    required String operationId,
    required int baseVersion,
    required Map<String, Object?> changes,
  }) async {
    attempts++;
    if (fail) throw StateError('simulated offline browser transport');
    return baseVersion + 1;
  }
}
