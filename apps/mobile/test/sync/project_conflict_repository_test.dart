import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_operation.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';
import 'package:ai_video_drama/sync/project_conflict_repository.dart';
import 'package:ai_video_drama/sync/sync_transport.dart';

class FakeProjectSnapshotTransport implements ProjectSnapshotTransport {
  FakeProjectSnapshotTransport(this.snapshot);

  LocalProjectSnapshot? snapshot;
  Object? error;
  int calls = 0;

  @override
  Future<LocalProjectSnapshot> fetchProject({
    required String ownerId,
    required String projectId,
  }) async {
    calls++;
    if (error case final failure?) throw failure;
    return snapshot!;
  }
}

void main() {
  late OutboxStore store;

  setUpAll(sqfliteFfiInit);

  setUp(() async {
    final database = await databaseFactoryFfi.openDatabase(inMemoryDatabasePath);
    store = OutboxStore(database);
    await store.initialize();
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: 'owner-1',
        projectId: 'project-1',
        title: 'Local draft',
        serverVersion: 1,
        updatedAt: DateTime.utc(2026, 12, 12),
      ),
    );
  });

  tearDown(() => store.close());

  OutboxOperation operation(String id, int version) => OutboxOperation(
        operationId: id,
        ownerId: 'owner-1',
        projectId: 'project-1',
        baseVersion: version,
        changes: {'title': 'Offline $id'},
        createdAt: DateTime.utc(2026, 12, 12),
      );

  LocalProjectSnapshot serverSnapshot(int version) => LocalProjectSnapshot(
        ownerId: 'owner-1',
        projectId: 'project-1',
        title: 'Server v$version',
        serverVersion: version,
        updatedAt: DateTime.utc(2026, 12, 12, 3),
      );

  test('fetches a fresh snapshot and rebases local queue', () async {
    await store.enqueue(operation('first', 1));
    await store.enqueue(operation('second', 2));
    final transport = FakeProjectSnapshotTransport(serverSnapshot(7));
    final repository = ProjectConflictRepository(
      store: store,
      transport: transport,
    );

    final result = await repository.resolve(
      ownerId: 'owner-1',
      projectId: 'project-1',
      keepLocalChanges: true,
    );

    expect(result.serverVersion, 7);
    expect(transport.calls, 1);
    final pending = await store.pendingForOwner('owner-1');
    expect(pending.map((item) => item.baseVersion), [7, 8]);
    expect((await store.projectForOwner('owner-1', 'project-1'))!.title,
        'Offline second');
  });

  test('keep-server discards only the first conflicted operation', () async {
    await store.enqueue(operation('conflicted', 1));
    await store.enqueue(operation('later', 2));
    final repository = ProjectConflictRepository(
      store: store,
      transport: FakeProjectSnapshotTransport(serverSnapshot(4)),
    );

    await repository.resolve(
      ownerId: 'owner-1',
      projectId: 'project-1',
      keepLocalChanges: false,
    );

    final pending = await store.pendingForOwner('owner-1');
    expect(pending.map((item) => item.operationId), ['later']);
    expect(pending.single.baseVersion, 4);
    expect((await store.projectForOwner('owner-1', 'project-1'))!.title,
        'Offline later');
  });

  test('a repeated conflict fetches a newer snapshot before rebasing again', () async {
    await store.enqueue(operation('first', 1));
    final transport = FakeProjectSnapshotTransport(serverSnapshot(5));
    final repository = ProjectConflictRepository(
      store: store,
      transport: transport,
    );

    await repository.resolve(
      ownerId: 'owner-1',
      projectId: 'project-1',
      keepLocalChanges: true,
    );
    transport.snapshot = serverSnapshot(9);
    await repository.resolve(
      ownerId: 'owner-1',
      projectId: 'project-1',
      keepLocalChanges: true,
    );

    expect(transport.calls, 2);
    expect((await store.pendingForOwner('owner-1')).single.baseVersion, 9);
    expect((await store.projectForOwner('owner-1', 'project-1'))!.serverVersion,
        9);
  });

  test('failed snapshot retrieval leaves queued operations untouched', () async {
    await store.enqueue(operation('first', 1));
    final transport = FakeProjectSnapshotTransport(serverSnapshot(5))
      ..error = const UnauthenticatedSyncException();
    final repository = ProjectConflictRepository(
      store: store,
      transport: transport,
    );

    await expectLater(
      repository.resolve(
        ownerId: 'owner-1',
        projectId: 'project-1',
        keepLocalChanges: true,
      ),
      throwsA(isA<UnauthenticatedSyncException>()),
    );
    final pending = await store.pendingForOwner('owner-1');
    expect(pending.single.baseVersion, 1);
    expect(pending.single.operationId, 'first');
  });

  test('rejects a snapshot for a different owner or project', () async {
    await store.enqueue(operation('first', 1));
    final repository = ProjectConflictRepository(
      store: store,
      transport: FakeProjectSnapshotTransport(
        LocalProjectSnapshot(
          ownerId: 'other-owner',
          projectId: 'project-1',
          title: 'Wrong owner',
          serverVersion: 3,
          updatedAt: DateTime.utc(2026, 12, 12),
        ),
      ),
    );

    await expectLater(
      repository.resolve(
        ownerId: 'owner-1',
        projectId: 'project-1',
        keepLocalChanges: true,
      ),
      throwsA(isA<FormatException>()),
    );
    expect((await store.pendingForOwner('owner-1')).single.baseVersion, 1);
  });
}
