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
