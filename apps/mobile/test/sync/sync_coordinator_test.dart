import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'package:ai_video_drama/sync/change_feed_sync_runner.dart';
import 'package:ai_video_drama/sync/outbox_operation.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';
import 'package:ai_video_drama/sync/outbox_sync_runner.dart';
import 'package:ai_video_drama/sync/project_change.dart';
import 'package:ai_video_drama/sync/sync_coordinator.dart';
import 'package:ai_video_drama/sync/sync_transport.dart';

class RecordingChangesTransport implements ProjectChangesTransport {
  RecordingChangesTransport(this.events, {this.failure});

  final List<String> events;
  final Object? failure;

  @override
  Future<ProjectChangesPage> fetchProjectChanges({
    required int afterCursor,
    int limit = 100,
  }) async {
    events.add('pull');
    if (failure != null) throw failure!;
    return ProjectChangesPage(changes: const [], nextCursor: afterCursor);
  }
}

class BlockingChangesTransport implements ProjectChangesTransport {
  BlockingChangesTransport(this.events, this.started, this.release);

  final List<String> events;
  final Completer<void> started;
  final Completer<void> release;

  @override
  Future<ProjectChangesPage> fetchProjectChanges({
    required int afterCursor,
    int limit = 100,
  }) async {
    events.add('pull');
    started.complete();
    await release.future;
    return ProjectChangesPage(changes: const [], nextCursor: afterCursor);
  }
}

class RecordingSyncTransport implements SyncTransport {
  RecordingSyncTransport(this.events);

  final List<String> events;

  @override
  Future<int> sendOperation({
    required String projectId,
    required String operationId,
    required int baseVersion,
    required Map<String, Object?> changes,
  }) async {
    events.add('push');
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

  Future<void> enqueuePendingEdit() async {
    await store.enqueue(
      OutboxOperation(
        operationId: 'operation-1',
        ownerId: 'owner-1',
        projectId: 'project-1',
        baseVersion: 1,
        changes: const {'title': 'Updated drama'},
        createdAt: DateTime.utc(2026, 12, 12),
      ),
    );
  }

  test('pulls server changes before pushing queued edits', () async {
    await enqueuePendingEdit();
    final events = <String>[];
    final coordinator = SyncCoordinator(
      changeFeedRunner: ChangeFeedSyncRunner(
        store: store,
        transport: RecordingChangesTransport(events),
      ),
      outboxRunner: OutboxSyncRunner(
        store: store,
        transport: RecordingSyncTransport(events),
      ),
    );

    final result = await coordinator.runOnce('owner-1');

    expect(events, ['pull', 'push']);
    expect(result.pull.appliedChanges, 0);
    expect(result.push.acknowledged, 1);
    expect(coordinator.status, SyncCoordinatorStatus.complete);
    expect(coordinator.lastError, isNull);
    expect(await store.pendingForOwner('owner-1'), isEmpty);
  });

  test('does not push when pulling the change feed fails', () async {
    await enqueuePendingEdit();
    final events = <String>[];
    final failure = StateError('network unavailable');
    final coordinator = SyncCoordinator(
      changeFeedRunner: ChangeFeedSyncRunner(
        store: store,
        transport: RecordingChangesTransport(events, failure: failure),
      ),
      outboxRunner: OutboxSyncRunner(
        store: store,
        transport: RecordingSyncTransport(events),
      ),
    );

    await expectLater(
      coordinator.runOnce('owner-1'),
      throwsA(same(failure)),
    );

    expect(events, ['pull']);
    expect(coordinator.status, SyncCoordinatorStatus.failed);
    expect(coordinator.lastError, same(failure));
    expect(await store.pendingForOwner('owner-1'), hasLength(1));
  });

  test('rejects overlapping sync cycles', () async {
    final events = <String>[];
    final started = Completer<void>();
    final release = Completer<void>();
    final coordinator = SyncCoordinator(
      changeFeedRunner: ChangeFeedSyncRunner(
        store: store,
        transport: BlockingChangesTransport(events, started, release),
      ),
      outboxRunner: OutboxSyncRunner(
        store: store,
        transport: RecordingSyncTransport(events),
      ),
    );

    final firstRun = coordinator.runOnce('owner-1');
    await started.future;
    await expectLater(coordinator.runOnce('owner-1'), throwsStateError);
    release.complete();
    await firstRun;
    expect(events, ['pull']);
    expect(coordinator.status, SyncCoordinatorStatus.complete);
  });

  test('rejects blank owner IDs without starting a cycle', () async {
    final events = <String>[];
    final coordinator = SyncCoordinator(
      changeFeedRunner: ChangeFeedSyncRunner(
        store: store,
        transport: RecordingChangesTransport(events),
      ),
      outboxRunner: OutboxSyncRunner(
        store: store,
        transport: RecordingSyncTransport(events),
      ),
    );

    await expectLater(coordinator.runOnce(' '), throwsArgumentError);
    expect(events, isEmpty);
    expect(coordinator.status, SyncCoordinatorStatus.idle);
  });
}
