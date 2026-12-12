import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'package:ai_video_drama/sync/change_feed_sync_runner.dart';
import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';
import 'package:ai_video_drama/sync/outbox_sync_runner.dart';
import 'package:ai_video_drama/sync/project_change.dart';
import 'package:ai_video_drama/sync/project_conflict_repository.dart';
import 'package:ai_video_drama/sync/project_repository.dart';
import 'package:ai_video_drama/sync/project_workspace_screen.dart';
import 'package:ai_video_drama/sync/sync_coordinator.dart';
import 'package:ai_video_drama/sync/sync_transport.dart';

class FakeProjectListTransport implements ProjectListTransport {
  FakeProjectListTransport(this.projects);

  final List<LocalProjectSnapshot> projects;
  int calls = 0;

  @override
  Future<List<LocalProjectSnapshot>> fetchProjects({
    required String ownerId,
    int offset = 0,
    int limit = 50,
  }) async {
    calls++;
    return projects.where((project) => project.ownerId == ownerId).toList();
  }
}

class FakeProjectChangesTransport implements ProjectChangesTransport {
  FakeProjectChangesTransport(this.events, {this.failure});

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

class FakeSyncTransport implements SyncTransport {
  FakeSyncTransport(this.events);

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

class FakeProjectSnapshotTransport implements ProjectSnapshotTransport {
  FakeProjectSnapshotTransport(this.snapshot);

  final LocalProjectSnapshot snapshot;

  @override
  Future<LocalProjectSnapshot> fetchProject({
    required String ownerId,
    required String projectId,
  }) async => snapshot;
}

Future<void> pumpWorkspace(WidgetTester tester) async {
  // SQLite FFI work completes on the real async event loop, not the widget
  // test's fake clock. Pump between short real-time waits so each async
  // repository/sync continuation can rebuild before the next interaction.
  for (var attempt = 0; attempt < 40; attempt++) {
    await tester.pump();
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 50)),
    );
    await tester.pump();
  }
}

void main() {
  late OutboxStore store;
  late LocalProjectSnapshot initialProject;

  setUpAll(sqfliteFfiInit);

  setUp(() async {
    final database = await databaseFactoryFfi.openDatabase(inMemoryDatabasePath);
    store = OutboxStore(database);
    await store.initialize();
    initialProject = LocalProjectSnapshot(
      ownerId: 'owner-1',
      projectId: 'project-1',
      title: 'Original drama',
      premise: 'A mystery in Manila',
      serverVersion: 1,
      updatedAt: DateTime.utc(2026, 12, 12),
    );
    await store.cacheProjectIfAbsent(initialProject);
  });

  tearDown(() => store.close());

  Widget workspace({
    List<LocalProjectSnapshot>? remoteProjects,
    LocalProjectSnapshot? serverSnapshot,
    List<String>? events,
    Object? pullFailure,
  }) {
    final syncEvents = events ?? <String>[];
    final projectRepository = ProjectRepository(
      store: store,
      transport: FakeProjectListTransport(remoteProjects ?? [initialProject]),
    );
    final coordinator = SyncCoordinator(
      changeFeedRunner: ChangeFeedSyncRunner(
        store: store,
        transport: FakeProjectChangesTransport(
          syncEvents,
          failure: pullFailure,
        ),
      ),
      outboxRunner: OutboxSyncRunner(
        store: store,
        transport: FakeSyncTransport(syncEvents),
      ),
    );
    final conflictRepository = ProjectConflictRepository(
      store: store,
      transport: FakeProjectSnapshotTransport(
        serverSnapshot ??
            LocalProjectSnapshot(
              ownerId: 'owner-1',
              projectId: 'project-1',
              title: 'Server drama',
              premise: 'Updated premise',
              serverVersion: 2,
              updatedAt: DateTime.utc(2026, 12, 12, 1),
            ),
      ),
    );

    return MaterialApp(
      home: ProjectWorkspaceScreen(
        ownerId: 'owner-1',
        repository: projectRepository,
        outboxStore: store,
        syncCoordinator: coordinator,
        conflictRepository: conflictRepository,
      ),
    );
  }

  testWidgets('loads owner projects from the repository', (tester) async {
    await tester.pumpWidget(workspace());
    await pumpWorkspace(tester);

    expect(find.text('Your projects'), findsOneWidget);
    expect(find.text('Original drama'), findsOneWidget);
    expect(find.text('draft · version 1'), findsOneWidget);
  });

  testWidgets('rename performs an optimistic local edit and queues it', (tester) async {
    await tester.pumpWidget(workspace());
    await pumpWorkspace(tester);

    await tester.tap(find.byTooltip('Rename Original drama'));
    await pumpWorkspace(tester);
    await tester.enterText(find.byType(TextField), 'New drama title');
    await tester.tap(find.text('Save'));
    await pumpWorkspace(tester);

    expect((await store.projectForOwner('owner-1', 'project-1'))!.title,
        'New drama title');
    final pending = await store.pendingForOwner('owner-1');
    expect(pending, hasLength(1));
    expect(pending.single.changes, {'title': 'New drama title'});
    expect(find.text('New drama title'), findsOneWidget);
  });

  testWidgets('manual sync pulls before pushing and reports the result',
      (tester) async {
    final events = <String>[];
    await store.editProjectOffline(
      ownerId: 'owner-1',
      projectId: 'project-1',
      operationId: 'operation-1',
      title: 'Queued title',
      createdAt: DateTime.utc(2026, 12, 12, 2),
    );
    await tester.pumpWidget(workspace(events: events));
    await pumpWorkspace(tester);

    await tester.tap(find.byTooltip('Sync now'));
    await pumpWorkspace(tester);

    expect(events, ['pull', 'push']);
    expect(find.textContaining('1 changes uploaded'), findsOneWidget);
    expect(await store.pendingForOwner('owner-1'), isEmpty);
  });

  testWidgets('failed change-feed pull is shown and queued writes remain',
      (tester) async {
    final events = <String>[];
    await store.editProjectOffline(
      ownerId: 'owner-1',
      projectId: 'project-1',
      operationId: 'operation-1',
      title: 'Queued title',
      createdAt: DateTime.utc(2026, 12, 12, 2),
    );
    await tester.pumpWidget(
      workspace(events: events, pullFailure: StateError('network unavailable')),
    );
    await pumpWorkspace(tester);

    await tester.tap(find.byTooltip('Sync now'));
    await pumpWorkspace(tester);

    expect(events, ['pull']);
    expect(find.textContaining('Sync did not complete:'), findsOneWidget);
    expect(find.textContaining('network unavailable'), findsOneWidget);
    expect(await store.pendingForOwner('owner-1'), hasLength(1));
  });

  testWidgets('server conflict choice refreshes snapshot and clears the queue',
      (tester) async {
    await store.editProjectOffline(
      ownerId: 'owner-1',
      projectId: 'project-1',
      operationId: 'operation-conflict',
      title: 'My local title',
      createdAt: DateTime.utc(2026, 12, 12, 2),
    );
    await store.recordAttempt(
      'operation-conflict',
      error: 'Sync conflict: stale project version',
    );
    final server = LocalProjectSnapshot(
      ownerId: 'owner-1',
      projectId: 'project-1',
      title: 'Authoritative server title',
      premise: 'Server premise',
      serverVersion: 4,
      updatedAt: DateTime.utc(2026, 12, 12, 3),
    );

    await tester.pumpWidget(workspace(serverSnapshot: server));
    await pumpWorkspace(tester);

    expect(find.text('Project changes conflict'), findsOneWidget);
    await tester.tap(find.text('Use server version'));
    await pumpWorkspace(tester);

    final cached = await store.projectForOwner('owner-1', 'project-1');
    expect(cached!.title, 'Authoritative server title');
    expect(cached.serverVersion, 4);
    expect(await store.pendingForOwner('owner-1'), isEmpty);
    expect(find.text('Project changes conflict'), findsNothing);
  });
}
