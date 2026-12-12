import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'package:ai_video_drama/sync/change_feed_sync_runner.dart';
import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_operation.dart';
import 'package:ai_video_drama/sync/outbox_sync_runner.dart';
import 'package:ai_video_drama/sync/project_workspace_dependencies.dart';
import 'package:ai_video_drama/sync/project_workspace_screen.dart';
import 'package:ai_video_drama/sync/sync_cycle_result.dart';

class FakeWorkspaceRepository implements ProjectWorkspaceRepository {
  FakeWorkspaceRepository(this.projects, this.outbox);

  final List<LocalProjectSnapshot> projects;
  final FakeWorkspaceOutbox outbox;
  int reads = 0;

  @override
  Future<List<LocalProjectSnapshot>> getProjects(String ownerId) async {
    reads++;
    return projects.where((project) => project.ownerId == ownerId).toList();
  }

  @override
  Future<OutboxOperation> updateProjectTitle({
    required String ownerId,
    required String projectId,
    required String operationId,
    required String title,
    required DateTime createdAt,
  }) async {
    final index = projects.indexWhere(
      (project) => project.ownerId == ownerId && project.projectId == projectId,
    );
    if (index < 0) throw StateError('Project not found.');
    final current = projects[index];
    final operation = OutboxOperation(
      operationId: operationId,
      ownerId: ownerId,
      projectId: projectId,
      baseVersion: current.serverVersion,
      changes: {'title': title.trim()},
      createdAt: createdAt,
    );
    projects[index] = LocalProjectSnapshot(
      ownerId: current.ownerId,
      projectId: current.projectId,
      title: title.trim(),
      premise: current.premise,
      genre: current.genre,
      status: current.status,
      serverVersion: current.serverVersion,
      updatedAt: createdAt,
    );
    outbox.operations.add(operation);
    return operation;
  }

  void applyServerSnapshot(LocalProjectSnapshot snapshot) {
    final index = projects.indexWhere(
      (project) =>
          project.ownerId == snapshot.ownerId &&
          project.projectId == snapshot.projectId,
    );
    if (index >= 0) projects[index] = snapshot;
  }
}

class FakeWorkspaceOutbox implements ProjectWorkspaceOutbox {
  final List<OutboxOperation> operations = [];

  @override
  Future<List<OutboxOperation>> pendingForOwner(String ownerId) async {
    return operations.where((operation) => operation.ownerId == ownerId).toList();
  }
}

class FakeWorkspaceSync implements ProjectWorkspaceSync {
  FakeWorkspaceSync(this.events, this.outbox, {this.failure});

  final List<String> events;
  final FakeWorkspaceOutbox outbox;
  final Object? failure;

  @override
  Future<SyncCycleResult> runOnce(String ownerId) async {
    events.add('pull');
    if (failure != null) throw failure!;
    events.add('push');
    outbox.operations.removeWhere((operation) => operation.ownerId == ownerId);
    return const SyncCycleResult(
      pull: ChangeFeedSyncResult(appliedChanges: 0, cursor: 0),
      push: SyncRunResult(acknowledged: 1, conflicts: 0, failed: 0),
    );
  }
}

class FakeWorkspaceConflictResolver
    implements ProjectWorkspaceConflictResolver {
  FakeWorkspaceConflictResolver(this.snapshot, this.repository, this.outbox);

  final LocalProjectSnapshot snapshot;
  final FakeWorkspaceRepository repository;
  final FakeWorkspaceOutbox outbox;
  bool? lastKeepLocalChanges;

  @override
  Future<LocalProjectSnapshot> resolve({
    required String ownerId,
    required String projectId,
    required bool keepLocalChanges,
  }) async {
    lastKeepLocalChanges = keepLocalChanges;
    repository.applyServerSnapshot(snapshot);
    if (!keepLocalChanges && outbox.operations.isNotEmpty) {
      outbox.operations.removeAt(0);
    }
    return snapshot;
  }
}

Future<void> pumpWorkspace(WidgetTester tester) async {
  // The workspace dependencies are deterministic fakes, so normal widget-test
  // pumping is sufficient; no real-time wait or SQLite FFI event loop is used.
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 1));
}

void main() {
  late FakeWorkspaceOutbox outbox;
  late FakeWorkspaceRepository repository;
  late LocalProjectSnapshot initialProject;

  setUp(() {
    outbox = FakeWorkspaceOutbox();
    initialProject = LocalProjectSnapshot(
      ownerId: 'owner-1',
      projectId: 'project-1',
      title: 'Original drama',
      premise: 'A mystery in Manila',
      serverVersion: 1,
      updatedAt: DateTime.utc(2026, 12, 12),
    );
    repository = FakeWorkspaceRepository([initialProject], outbox);
  });

  Widget workspace({
    LocalProjectSnapshot? serverSnapshot,
    List<String>? events,
    Object? pullFailure,
  }) {
    final syncEvents = events ?? <String>[];
    final coordinator = FakeWorkspaceSync(
      syncEvents,
      outbox,
      failure: pullFailure,
    );
    final conflictResolver = FakeWorkspaceConflictResolver(
      serverSnapshot ??
          LocalProjectSnapshot(
            ownerId: 'owner-1',
            projectId: 'project-1',
            title: 'Server drama',
            premise: 'Updated premise',
            serverVersion: 2,
            updatedAt: DateTime.utc(2026, 12, 12, 1),
          ),
      repository,
      outbox,
    );

    return MaterialApp(
      home: ProjectWorkspaceScreen(
        ownerId: 'owner-1',
        repository: repository,
        outboxStore: outbox,
        syncCoordinator: coordinator,
        conflictRepository: conflictResolver,
      ),
    );
  }

  testWidgets('loads owner projects from the repository', (tester) async {
    await tester.pumpWidget(workspace());
    await pumpWorkspace(tester);

    expect(find.text('Your projects'), findsOneWidget);
    expect(find.text('Original drama'), findsOneWidget);
    expect(find.text('draft · version 1'), findsOneWidget);
    expect(repository.reads, 1);
  });

  testWidgets('rename performs an optimistic local edit and queues it',
      (tester) async {
    await tester.pumpWidget(workspace());
    await pumpWorkspace(tester);

    await tester.tap(find.byTooltip('Rename Original drama'));
    await pumpWorkspace(tester);
    await tester.enterText(find.byType(TextField), 'New drama title');
    await tester.tap(find.text('Save'));
    await pumpWorkspace(tester);

    expect(repository.projects.single.title, 'New drama title');
    expect(outbox.operations, hasLength(1));
    expect(outbox.operations.single.changes, {'title': 'New drama title'});
    expect(find.text('New drama title'), findsOneWidget);
  });

  testWidgets('manual sync pulls before pushing and reports the result',
      (tester) async {
    outbox.operations.add(
      OutboxOperation(
        operationId: 'operation-1',
        ownerId: 'owner-1',
        projectId: 'project-1',
        baseVersion: 1,
        changes: {'title': 'Queued title'},
        createdAt: DateTime.utc(2026, 12, 12, 2),
      ),
    );
    final events = <String>[];
    await tester.pumpWidget(workspace(events: events));
    await pumpWorkspace(tester);

    await tester.tap(find.byTooltip('Sync now'));
    await pumpWorkspace(tester);

    expect(events, ['pull', 'push']);
    expect(find.textContaining('1 changes uploaded'), findsOneWidget);
    expect(outbox.operations, isEmpty);
  });

  testWidgets('failed change-feed pull is shown and queued writes remain',
      (tester) async {
    outbox.operations.add(
      OutboxOperation(
        operationId: 'operation-1',
        ownerId: 'owner-1',
        projectId: 'project-1',
        baseVersion: 1,
        changes: {'title': 'Queued title'},
        createdAt: DateTime.utc(2026, 12, 12, 2),
      ),
    );
    final events = <String>[];
    await tester.pumpWidget(
      workspace(
        events: events,
        pullFailure: StateError('network unavailable'),
      ),
    );
    await pumpWorkspace(tester);

    await tester.tap(find.byTooltip('Sync now'));
    await pumpWorkspace(tester);

    expect(events, ['pull']);
    expect(find.textContaining('Sync did not complete:'), findsOneWidget);
    expect(find.textContaining('network unavailable'), findsOneWidget);
    expect(outbox.operations, hasLength(1));
  });

  testWidgets('server conflict choice refreshes snapshot and clears the queue',
      (tester) async {
    outbox.operations.add(
      OutboxOperation(
        operationId: 'operation-conflict',
        ownerId: 'owner-1',
        projectId: 'project-1',
        baseVersion: 1,
        changes: {'title': 'My local title'},
        createdAt: DateTime.utc(2026, 12, 12, 2),
        attempts: 1,
        lastError: 'Sync conflict: stale project version',
      ),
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

    expect(repository.projects.single.title, 'Authoritative server title');
    expect(repository.projects.single.serverVersion, 4);
    expect(outbox.operations, isEmpty);
    expect(find.text('Project changes conflict'), findsNothing);
  });
}
