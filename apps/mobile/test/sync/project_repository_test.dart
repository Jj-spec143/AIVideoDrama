import 'package:http/http.dart' as http;
import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';
import 'package:ai_video_drama/sync/project_repository.dart';
import 'package:ai_video_drama/sync/sync_transport.dart';

class FakeProjectListTransport implements ProjectListTransport {
  FakeProjectListTransport(this.projects);

  final List<LocalProjectSnapshot> projects;
  Object? error;

  @override
  Future<List<LocalProjectSnapshot>> fetchProjects({
    required String ownerId,
    int offset = 0,
    int limit = 50,
  }) async {
    if (error != null) throw error!;
    return projects.where((project) => project.ownerId == ownerId).toList();
  }

  test('updates a project optimistically and enqueues one sync operation', () async {
    await store.cacheProjectIfAbsent(project(title: 'Before edit'));
    final repository = ProjectRepository(
      store: store,
      transport: FakeProjectListTransport([]),
    );

    final operation = await repository.updateProjectTitle(
      ownerId: 'owner-1',
      projectId: 'project-1',
      operationId: 'operation-1',
      title: '  Updated title  ',
      createdAt: DateTime.utc(2026, 12, 12, 1),
    );

    expect(operation.baseVersion, 1);
    expect(operation.changes, {'title': 'Updated title'});
    expect((await store.projectForOwner('owner-1', 'project-1'))!.title,
        'Updated title');
    expect(await store.pendingForOwner('owner-1'), hasLength(1));
  });

  test('replaying the same repository write is idempotent', () async {
    await store.cacheProjectIfAbsent(project());
    final repository = ProjectRepository(
      store: store,
      transport: FakeProjectListTransport([]),
    );
    final arguments = {
      'ownerId': 'owner-1',
      'projectId': 'project-1',
      'operationId': 'operation-replay',
      'title': 'Updated once',
      'createdAt': DateTime.utc(2026, 12, 12, 2),
    };

    final first = await repository.updateProjectTitle(
      ownerId: arguments['ownerId']!,
      projectId: arguments['projectId']!,
      operationId: arguments['operationId']!,
      title: arguments['title']!,
      createdAt: arguments['createdAt']! as DateTime,
    );
    final replay = await repository.updateProjectTitle(
      ownerId: arguments['ownerId']!,
      projectId: arguments['projectId']!,
      operationId: arguments['operationId']!,
      title: arguments['title']!,
      createdAt: arguments['createdAt']! as DateTime,
    );

    expect(replay.operationId, first.operationId);
    expect(await store.pendingForOwner('owner-1'), hasLength(1));
  });

  test('rejects operation ID reuse with a different title', () async {
    await store.cacheProjectIfAbsent(project());
    final repository = ProjectRepository(
      store: store,
      transport: FakeProjectListTransport([]),
    );
    await repository.updateProjectTitle(
      ownerId: 'owner-1',
      projectId: 'project-1',
      operationId: 'operation-reused',
      title: 'First title',
      createdAt: DateTime.utc(2026, 12, 12, 3),
    );

    await expectLater(
      repository.updateProjectTitle(
        ownerId: 'owner-1',
        projectId: 'project-1',
        operationId: 'operation-reused',
        title: 'Different title',
        createdAt: DateTime.utc(2026, 12, 12, 4),
      ),
      throwsStateError,
    );
    expect((await store.projectForOwner('owner-1', 'project-1'))!.title,
        'First title');
  });

  test('rejects edits to projects outside the active account cache', () async {
    await store.cacheProjectIfAbsent(project(owner: 'owner-1'));
    final repository = ProjectRepository(
      store: store,
      transport: FakeProjectListTransport([]),
    );

    await expectLater(
      repository.updateProjectTitle(
        ownerId: 'owner-2',
        projectId: 'project-1',
        operationId: 'operation-other-owner',
        title: 'Must not leak',
        createdAt: DateTime.utc(2026, 12, 12, 5),
      ),
      throwsStateError,
    );
    expect(await store.pendingForOwner('owner-2'), isEmpty);
  });

  test('rejects blank titles before writing', () async {
    await store.cacheProjectIfAbsent(project());
    final repository = ProjectRepository(
      store: store,
      transport: FakeProjectListTransport([]),
    );

    await expectLater(
      repository.updateProjectTitle(
        ownerId: 'owner-1',
        projectId: 'project-1',
        operationId: 'operation-blank',
        title: '  ',
        createdAt: DateTime.utc(2026, 12, 12, 6),
      ),
      throwsArgumentError,
    );
    expect(await store.pendingForOwner('owner-1'), isEmpty);
  });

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

  LocalProjectSnapshot project({
    String owner = 'owner-1',
    String id = 'project-1',
    String title = 'Remote project',
    int version = 1,
  }) => LocalProjectSnapshot(
        ownerId: owner,
        projectId: id,
        title: title,
        serverVersion: version,
        updatedAt: DateTime.utc(2026, 12, 12),
      );

  test('seeds the local cache from the authenticated remote project list', () async {
    final repository = ProjectRepository(
      store: store,
      transport: FakeProjectListTransport([project(), project(id: 'project-2')]),
    );

    final projects = await repository.getProjects('owner-1');

    expect(projects.map((item) => item.projectId), ['project-1', 'project-2']);
    expect(await store.projectsForOwner('owner-1'), hasLength(2));
    expect(await store.projectsForOwner('owner-2'), isEmpty);
  });

  test('returns cached projects when the remote service is unavailable', () async {
    await store.cacheProjectIfAbsent(project(title: 'Cached title'));
    final transport = FakeProjectListTransport([]);
    transport.error = http.ClientException('offline');
    final repository = ProjectRepository(store: store, transport: transport);

    final projects = await repository.getProjects('owner-1');

    expect(projects.single.title, 'Cached title');
  });

  test('does not overwrite a cached project with stale remote data', () async {
    await store.cacheProjectIfAbsent(project(title: 'Local optimistic edit'));
    final repository = ProjectRepository(
      store: store,
      transport: FakeProjectListTransport([project(title: 'Old server title')]),
    );

    final projects = await repository.getProjects('owner-1');

    expect(projects.single.title, 'Local optimistic edit');
  });

  test('does not fall back to another account cache', () async {
    await store.cacheProjectIfAbsent(project(owner: 'owner-1'));
    final transport = FakeProjectListTransport([]);
    transport.error = http.ClientException('offline');
    final repository = ProjectRepository(store: store, transport: transport);

    await expectLater(repository.getProjects('owner-2'), throwsA(isA<http.ClientException>()));
  });

  test('rejects blank owner IDs before reading remote data', () async {
    final transport = FakeProjectListTransport([]);
    final repository = ProjectRepository(store: store, transport: transport);

    await expectLater(repository.getProjects(' '), throwsArgumentError);
  });
}
