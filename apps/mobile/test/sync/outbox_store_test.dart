import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:path/path.dart' as path;
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_operation.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';

void main() {
  late OutboxStore store;

  setUpAll(sqfliteFfiInit);

  setUp(() async {
    final database = await databaseFactoryFfi.openDatabase(inMemoryDatabasePath);
    store = OutboxStore(database);
    await store.initialize();
  });

  tearDown(() => store.close());

  OutboxOperation operation({
    String id = 'op-1',
    String owner = 'user-1',
    String project = 'project-1',
    int version = 3,
    String title = 'Offline edit',
  }) {
    return OutboxOperation(
      operationId: id,
      ownerId: owner,
      projectId: project,
      baseVersion: version,
      changes: {'title': title},
      createdAt: DateTime.utc(2026, 12, 12),
    );
  }

  test('persists queued operations and isolates owners', () async {
    await store.enqueue(operation());
    await store.enqueue(operation(id: 'op-2', owner: 'user-2'));

    final ownerQueue = await store.pendingForOwner('user-1');
    expect(ownerQueue, hasLength(1));
    expect(ownerQueue.single.operationId, 'op-1');
    expect(ownerQueue.single.changes['title'], 'Offline edit');
    expect(await store.pendingForOwner('user-2'), hasLength(1));
  });

  test('offline metadata edits are atomic and chain server versions', () async {
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: 'user-1',
        projectId: 'project-1',
        title: 'Original',
        serverVersion: 1,
        updatedAt: DateTime.utc(2026, 12, 12),
      ),
    );

    final first = await store.editProjectOffline(
      ownerId: 'user-1',
      projectId: 'project-1',
      operationId: 'edit-1',
      title: 'First offline title',
      createdAt: DateTime.utc(2026, 12, 12, 1),
    );
    final second = await store.editProjectOffline(
      ownerId: 'user-1',
      projectId: 'project-1',
      operationId: 'edit-2',
      title: 'Second offline title',
      createdAt: DateTime.utc(2026, 12, 12, 2),
    );

    expect(first.baseVersion, 1);
    expect(second.baseVersion, 2);
    expect((await store.projectForOwner('user-1', 'project-1'))!.title,
        'Second offline title');

    await store.acknowledge('edit-1', projectVersion: 2);
    expect((await store.projectForOwner('user-1', 'project-1'))!.serverVersion,
        2);
    await store.acknowledge('edit-2', projectVersion: 3);
    expect((await store.projectForOwner('user-1', 'project-1'))!.serverVersion,
        3);
  });

  test('same operation can be enqueued again but changed payload is rejected',
      () async {
    await store.enqueue(operation());
    await store.enqueue(operation());

    expect(await store.pendingForOwner('user-1'), hasLength(1));
    await expectLater(
      store.enqueue(operation(version: 4)),
      throwsA(isA<StateError>()),
    );
  });

  test('failed delivery increments retry metadata and acknowledgement deletes',
      () async {
    await store.enqueue(operation());
    await store.recordAttempt('op-1', error: 'network unavailable');

    final pending = await store.pendingForOwner('user-1');
    expect(pending.single.attempts, 1);
    expect(pending.single.lastError, 'network unavailable');

    await store.acknowledge('op-1');
    expect(await store.pendingForOwner('user-1'), isEmpty);
  });

  test('queued operations and cursors survive database reopen', () async {
    final directory = await Directory.systemTemp.createTemp('drama-outbox-');
    final databasePath = path.join(directory.path, 'outbox.sqlite');
    try {
      final firstDatabase =
          await databaseFactoryFfi.openDatabase(databasePath);
      final firstStore = OutboxStore(firstDatabase);
      await firstStore.initialize();
      await firstStore.enqueue(operation());
      await firstStore.saveCursor('user-1', 18);
      await firstStore.close();

      final reopenedDatabase =
          await databaseFactoryFfi.openDatabase(databasePath);
      final reopenedStore = OutboxStore(reopenedDatabase);
      await reopenedStore.initialize();
      expect(await reopenedStore.pendingForOwner('user-1'), hasLength(1));
      expect(await reopenedStore.cursorForOwner('user-1'), 18);
      await reopenedStore.close();
    } finally {
      await directory.delete(recursive: true);
    }
  });

  test('keep-local conflict resolution rebases queued edits on server version', () async {
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: 'user-1',
        projectId: 'project-1',
        title: 'Local title',
        serverVersion: 1,
        updatedAt: DateTime.utc(2026, 12, 12),
      ),
    );
    await store.enqueue(operation(id: 'conflict', version: 1));
    await store.enqueue(operation(id: 'later', version: 2, title: 'later'));

    await store.resolveProjectConflict(
      ownerId: 'user-1',
      projectId: 'project-1',
      serverProject: LocalProjectSnapshot(
        ownerId: 'user-1',
        projectId: 'project-1',
        title: 'Server title',
        premise: 'Server premise',
        genre: 'Drama',
        status: 'draft',
        serverVersion: 7,
        updatedAt: DateTime.utc(2026, 12, 12, 3),
      ),
      keepLocalChanges: true,
    );

    final pending = await store.pendingForOwner('user-1');
    expect(pending.map((item) => item.baseVersion), [7, 8]);
    expect(pending.every((item) => item.attempts == 0), isTrue);
    final project = (await store.projectForOwner('user-1', 'project-1'))!;
    expect(project.serverVersion, 7);
    expect(project.title, 'later');
    expect(project.premise, 'Server premise');
  });

  test('keep-server resolution discards only conflicted operation and rebases later edits', () async {
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: 'user-1',
        projectId: 'project-1',
        title: 'Local title',
        serverVersion: 1,
        updatedAt: DateTime.utc(2026, 12, 12),
      ),
    );
    await store.enqueue(operation(id: 'conflict', version: 1));
    await store.enqueue(operation(id: 'later', version: 2, title: 'later'));

    await store.resolveProjectConflict(
      ownerId: 'user-1',
      projectId: 'project-1',
      serverProject: LocalProjectSnapshot(
        ownerId: 'user-1',
        projectId: 'project-1',
        title: 'Server title',
        serverVersion: 5,
        updatedAt: DateTime.utc(2026, 12, 12, 3),
      ),
      keepLocalChanges: false,
    );

    final pending = await store.pendingForOwner('user-1');
    expect(pending.map((item) => item.operationId), ['later']);
    expect(pending.single.baseVersion, 5);
    expect((await store.projectForOwner('user-1', 'project-1'))!.title, 'later');
  });

  test('sync cursor is persisted per owner and never moves backwards', () async {
    expect(await store.cursorForOwner('user-1'), 0);
    await store.saveCursor('user-1', 42);
    await store.saveCursor('user-1', 19);
    await store.saveCursor('user-2', 7);

    expect(await store.cursorForOwner('user-1'), 42);
    expect(await store.cursorForOwner('user-2'), 7);
  });
}
