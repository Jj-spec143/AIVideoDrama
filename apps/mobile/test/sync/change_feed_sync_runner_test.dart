import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

import 'package:ai_video_drama/sync/change_feed_sync_runner.dart';
import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';
import 'package:ai_video_drama/sync/project_change.dart';
import 'package:ai_video_drama/sync/sync_transport.dart';

class FakeProjectChangesTransport implements ProjectChangesTransport {
  FakeProjectChangesTransport(this.page);

  ProjectChangesPage page;
  int calls = 0;
  int? requestedCursor;

  @override
  Future<ProjectChangesPage> fetchProjectChanges({
    required int afterCursor,
    int limit = 100,
  }) async {
    calls++;
    requestedCursor = afterCursor;
    return page;
  }
}

ProjectChange change({
  required int cursor,
  required String eventType,
  required int baseVersion,
  required int projectVersion,
  required Map<String, Object?> changes,
  String projectId = 'project-1',
}) {
  return ProjectChange(
    cursor: cursor,
    projectId: projectId,
    eventType: eventType,
    baseVersion: baseVersion,
    projectVersion: projectVersion,
    changes: changes,
    createdAt: DateTime.utc(2026, 12, 12, 10),
  );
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

  test('pulls and atomically applies a create event and advances cursor', () async {
    final transport = FakeProjectChangesTransport(
      ProjectChangesPage(
        changes: [
          change(
            cursor: 4,
            eventType: 'project.created',
            baseVersion: 0,
            projectVersion: 1,
            changes: {
              'title': 'Remote drama',
              'premise': 'A remote premise',
              'genre': 'Mystery',
            },
          ),
        ],
        nextCursor: 4,
      ),
    );

    final result = await ChangeFeedSyncRunner(
      store: store,
      transport: transport,
    ).runOnce('owner-1');

    final cached = await store.projectForOwner('owner-1', 'project-1');
    expect(transport.requestedCursor, 0);
    expect(result.appliedChanges, 1);
    expect(result.cursor, 4);
    expect(await store.cursorForOwner('owner-1'), 4);
    expect(cached!.title, 'Remote drama');
    expect(cached.premise, 'A remote premise');
    expect(cached.genre, 'Mystery');
    expect(cached.serverVersion, 1);
  });

  test('remote updates preserve locally pending fields but apply other fields', () async {
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: 'owner-1',
        projectId: 'project-1',
        title: 'Local optimistic title',
        premise: 'Old premise',
        serverVersion: 1,
        updatedAt: DateTime.utc(2026, 12, 12),
      ),
    );
    await store.editProjectOffline(
      ownerId: 'owner-1',
      projectId: 'project-1',
      operationId: 'local-title-edit',
      title: 'Local optimistic title',
      createdAt: DateTime.utc(2026, 12, 12, 9),
    );

    await store.applyChangePage(
      ownerId: 'owner-1',
      afterCursor: 0,
      page: ProjectChangesPage(
        changes: [
          change(
            cursor: 3,
            eventType: 'project.updated',
            baseVersion: 1,
            projectVersion: 2,
            changes: {
              'title': 'Remote title',
              'premise': 'Remote premise',
            },
          ),
        ],
        nextCursor: 3,
      ),
    );

    final cached = await store.projectForOwner('owner-1', 'project-1');
    expect(cached!.title, 'Local optimistic title');
    expect(cached.premise, 'Remote premise');
    expect(cached.serverVersion, 2);
    expect(await store.cursorForOwner('owner-1'), 3);
    expect((await store.pendingForOwner('owner-1')).single.baseVersion, 1);
  });

  test('failed page application rolls back project changes and cursor', () async {
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: 'owner-1',
        projectId: 'project-1',
        title: 'Original',
        serverVersion: 1,
        updatedAt: DateTime.utc(2026, 12, 12),
      ),
    );

    await expectLater(
      store.applyChangePage(
        ownerId: 'owner-1',
        afterCursor: 0,
        page: ProjectChangesPage(
          changes: [
            change(
              cursor: 2,
              eventType: 'project.updated',
              baseVersion: 1,
              projectVersion: 2,
              changes: {
                'title': 'Would be applied',
                'unexpected_field': 'reject',
              },
            ),
          ],
          nextCursor: 2,
        ),
      ),
      throwsA(isA<FormatException>()),
    );

    expect((await store.projectForOwner('owner-1', 'project-1'))!.title,
        'Original');
    expect(await store.cursorForOwner('owner-1'), 0);
  });

  test('page cursor must match persisted owner cursor', () async {
    await store.saveCursor('owner-1', 5);
    await expectLater(
      store.applyChangePage(
        ownerId: 'owner-1',
        afterCursor: 4,
        page: const ProjectChangesPage(changes: [], nextCursor: 6),
      ),
      throwsA(isA<StateError>()),
    );
    expect(await store.cursorForOwner('owner-1'), 5);
  });
}
