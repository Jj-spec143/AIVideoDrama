import 'dart:convert';
import 'dart:io';

import 'package:ai_video_drama/data/offline_project_store.dart';
import 'package:ai_video_drama/data/project_sync_service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  setUpAll(sqfliteFfiInit);

  Future<(OfflineProjectStore, Directory)> createStore() async {
    final directory = await Directory.systemTemp.createTemp('drama-sync-test-');
    final store = await OfflineProjectStore.open(
      databasePath: '${directory.path}/offline.sqlite',
      factory: databaseFactoryFfi,
    );
    return (store, directory);
  }

  test('outbox survives reopen and acknowledgements are idempotent', () async {
    final (store, directory) = await createStore();
    await store.cacheProject(
      id: 'project-1',
      title: 'Original title',
      serverVersion: 1,
    );

    final firstOperation = await store.queueProjectEdit(
      projectId: 'project-1',
      changes: {'title': 'Edited offline'},
    );
    final secondOperation = await store.queueProjectEdit(
      projectId: 'project-1',
      changes: {'premise': 'An offline premise'},
    );
    await store.close();

    final reopened = await OfflineProjectStore.open(
      databasePath: '${directory.path}/offline.sqlite',
      factory: databaseFactoryFfi,
    );
    final pending = await reopened.pendingOperations();
    expect(pending, hasLength(2));
    expect(pending.first.operationId, firstOperation);
    expect(pending.first.baseVersion, 1);
    expect(pending.first.changes['title'], 'Edited offline');
    expect(pending.last.operationId, secondOperation);
    expect(pending.last.baseVersion, 2);

    await reopened.acknowledgeOperation(
      operationId: firstOperation,
      appliedVersion: 2,
    );
    await reopened.acknowledgeOperation(
      operationId: firstOperation,
      appliedVersion: 2,
    );
    expect((await reopened.pendingOperations()).single.operationId, secondOperation);

    await reopened.acknowledgeOperation(
      operationId: secondOperation,
      appliedVersion: 3,
    );
    expect(await reopened.pendingOperations(), isEmpty);
    expect((await reopened.getProject('project-1'))!['server_version'], 3);

    await reopened.close();
    await directory.delete(recursive: true);
  });

  test('conflicts preserve local edits and cursor resumes after reopen', () async {
    final (store, directory) = await createStore();
    await store.cacheProject(
      id: 'project-2',
      title: 'Original title',
      serverVersion: 1,
    );
    final operationId = await store.queueProjectEdit(
      projectId: 'project-2',
      changes: {'title': 'Local edit'},
    );
    await store.markConflict(
      operationId: operationId,
      serverSnapshot: {
        'id': 'project-2',
        'title': 'Server edit',
        'version': 2,
      },
    );

    expect(await store.pendingOperations(), isEmpty);
    expect((await store.conflictedOperations()).single.serverSnapshot!['title'],
        'Server edit');
    expect(
      await store.applyServerSnapshot({
        'id': 'project-2',
        'title': 'Server edit',
        'version': 2,
      }),
      isFalse,
    );
    expect((await store.getProject('project-2'))!['title'], 'Local edit');
    await expectLater(
      store.queueProjectEdit(
        projectId: 'project-2',
        changes: {'genre': 'Mystery'},
      ),
      throwsA(isA<StateError>()),
    );

    await store.setCursor(5);
    await store.close();
    final reopened = await OfflineProjectStore.open(
      databasePath: '${directory.path}/offline.sqlite',
      factory: databaseFactoryFfi,
    );
    expect(await reopened.getCursor(), 5);
    await expectLater(reopened.setCursor(4), throwsA(isA<StateError>()));

    await reopened.close();
    await directory.delete(recursive: true);
  });

  test('sync service replays outbox then applies changes before advancing cursor',
      () async {
    final (store, directory) = await createStore();
    await store.cacheProject(
      id: 'project-3',
      title: 'Before sync',
      serverVersion: 1,
    );
    final operationId = await store.queueProjectEdit(
      projectId: 'project-3',
      changes: {'title': 'After sync'},
    );
    final requests = <http.Request>[];
    final client = MockClient((request) async {
      requests.add(request);
      if (request.url.path.endsWith('/operations')) {
        expect(request.headers['authorization'], 'Bearer test-token');
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        expect(body['operation_id'], operationId);
        return http.Response(
          jsonEncode({
            'operation_id': operationId,
            'status': 'applied',
            'applied_version': 2,
          }),
          200,
        );
      }
      return http.Response(
        jsonEncode({
          'changes': [
            {
              'cursor': 12,
              'project_id': 'project-3',
              'version': 2,
              'snapshot': {
                'id': 'project-3',
                'title': 'After sync',
                'premise': null,
                'genre': null,
                'status': 'draft',
                'version': 2,
              },
            }
          ],
          'next_cursor': 12,
        }),
        200,
      );
    });

    final service = ProjectSyncService(
      store: store,
      baseUri: Uri.parse('https://sync.example.test'),
      client: client,
    );
    final summary = await service.synchronize(accessToken: 'test-token');

    expect(summary.appliedOperations, 1);
    expect(summary.conflicts, 0);
    expect(summary.receivedChanges, 1);
    expect(summary.cursor, 12);
    expect(requests, hasLength(2));
    expect(await store.pendingOperations(), isEmpty);
    expect(await store.getCursor(), 12);
    expect((await store.getProject('project-3'))!['server_version'], 2);

    service.close();
    await store.close();
    await directory.delete(recursive: true);
  });

  test('interrupted change-feed fetch leaves cursor unchanged for replay', () async {
    final (store, directory) = await createStore();
    await store.cacheProject(
      id: 'project-4',
      title: 'Before interruption',
      serverVersion: 1,
    );
    final operationId = await store.queueProjectEdit(
      projectId: 'project-4',
      changes: {'title': 'After interruption'},
    );
    var changeFeedAttempts = 0;
    final client = MockClient((request) async {
      if (request.url.path.endsWith('/operations')) {
        return http.Response(
          jsonEncode({
            'operation_id': operationId,
            'status': 'applied',
            'applied_version': 2,
          }),
          200,
        );
      }
      changeFeedAttempts += 1;
      if (changeFeedAttempts == 1) {
        return http.Response(jsonEncode({'error': 'temporary outage'}), 503);
      }
      return http.Response(
        jsonEncode({
          'changes': [
            {
              'cursor': 7,
              'project_id': 'project-4',
              'version': 2,
              'snapshot': {
                'id': 'project-4',
                'title': 'After interruption',
                'premise': null,
                'genre': null,
                'status': 'draft',
                'version': 2,
              },
            }
          ],
          'next_cursor': 7,
        }),
        200,
      );
    });
    final service = ProjectSyncService(
      store: store,
      baseUri: Uri.parse('https://sync.example.test'),
      client: client,
    );

    await expectLater(
      service.synchronize(accessToken: 'test-token'),
      throwsA(isA<HttpException>()),
    );
    expect(await store.getCursor(), 0);
    expect(await store.pendingOperations(), isEmpty);

    final resumed = await service.synchronize(accessToken: 'test-token');
    expect(resumed.cursor, 7);
    expect(resumed.receivedChanges, 1);
    expect(await store.getCursor(), 7);
    expect(changeFeedAttempts, 2);

    service.close();
    await store.close();
    await directory.delete(recursive: true);
  });

  test('server refresh cannot replace pending edits or downgrade cached version',
      () async {
    final (store, directory) = await createStore();
    await store.cacheProject(
      id: 'project-5',
      title: 'Initial',
      serverVersion: 1,
    );
    await store.queueProjectEdit(
      projectId: 'project-5',
      changes: {'title': 'Local pending edit'},
    );

    await store.cacheProject(
      id: 'project-5',
      title: 'Server refresh',
      serverVersion: 2,
    );
    expect((await store.getProject('project-5'))!['title'], 'Local pending edit');

    await store.acknowledgeOperation(
      operationId: (await store.pendingOperations()).single.operationId,
      appliedVersion: 3,
    );
    await store.applyServerSnapshot({
      'id': 'project-5',
      'title': 'Older server snapshot',
      'premise': null,
      'genre': null,
      'status': 'draft',
      'version': 2,
    });
    final cached = await store.getProject('project-5');
    expect(cached!['title'], 'Local pending edit');
    expect(cached['server_version'], 3);

    await store.close();
    await directory.delete(recursive: true);
  });

  test('conflicted change-feed snapshots do not advance the sync cursor',
      () async {
    final (store, directory) = await createStore();
    await store.cacheProject(
      id: 'project-6',
      title: 'Original',
      serverVersion: 1,
    );
    final operationId = await store.queueProjectEdit(
      projectId: 'project-6',
      changes: {'title': 'Local edit'},
    );
    final client = MockClient((request) async {
      if (request.url.path.endsWith('/operations')) {
        return http.Response(
          jsonEncode({
            'detail': {
              'code': 'version_conflict',
              'current_version': 2,
              'server_project': {
                'id': 'project-6',
                'title': 'Server edit',
                'premise': null,
                'genre': null,
                'status': 'draft',
                'version': 2,
              },
            },
          }),
          409,
        );
      }
      return http.Response(
        jsonEncode({
          'changes': [
            {
              'cursor': 10,
              'project_id': 'project-6',
              'version': 2,
              'snapshot': {
                'id': 'project-6',
                'title': 'Server edit',
                'premise': null,
                'genre': null,
                'status': 'draft',
                'version': 2,
              },
            }
          ],
          'next_cursor': 10,
        }),
        200,
      );
    });
    final service = ProjectSyncService(
      store: store,
      baseUri: Uri.parse('https://sync.example.test'),
      client: client,
    );

    final summary = await service.synchronize(accessToken: 'test-token');

    expect(summary.conflicts, 1);
    expect(summary.cursor, 0);
    expect(await store.getCursor(), 0);
    expect((await store.getProject('project-6'))!['title'], 'Local edit');
    final conflicts = await store.conflictedOperations();
    expect(conflicts, hasLength(1));
    expect(conflicts.single.operationId, operationId);
    expect(conflicts.single.serverSnapshot!['title'], 'Server edit');

    service.close();
    await store.close();
    await directory.delete(recursive: true);
  });


  test('later edits for a conflicted project remain queued', () async {
    final (store, directory) = await createStore();
    await store.cacheProject(
      id: 'project-7',
      title: 'Original',
      serverVersion: 1,
    );
    final firstOperation = await store.queueProjectEdit(
      projectId: 'project-7',
      changes: {'title': 'First local edit'},
    );
    final secondOperation = await store.queueProjectEdit(
      projectId: 'project-7',
      changes: {'premise': 'Second local edit'},
    );
    var operationRequests = 0;
    final client = MockClient((request) async {
      if (request.url.path.endsWith('/operations')) {
        operationRequests += 1;
        return http.Response(
          jsonEncode({
            'detail': {
              'code': 'version_conflict',
              'current_version': 2,
              'server_project': {
                'id': 'project-7',
                'title': 'Server edit',
                'premise': null,
                'genre': null,
                'status': 'draft',
                'version': 2,
              },
            },
          }),
          409,
        );
      }
      return http.Response(
        jsonEncode({
          'changes': [
            {
              'cursor': 11,
              'project_id': 'project-7',
              'version': 2,
              'snapshot': {
                'id': 'project-7',
                'title': 'Server edit',
                'premise': null,
                'genre': null,
                'status': 'draft',
                'version': 2,
              },
            }
          ],
          'next_cursor': 11,
        }),
        200,
      );
    });
    final service = ProjectSyncService(
      store: store,
      baseUri: Uri.parse('https://sync.example.test'),
      client: client,
    );

    final summary = await service.synchronize(accessToken: 'test-token');

    expect(operationRequests, 1);
    expect(summary.conflicts, 1);
    expect(summary.cursor, 0);
    expect(await store.getCursor(), 0);
    expect((await store.conflictedOperations()).single.operationId, firstOperation);
    expect((await store.pendingOperations()).single.operationId, secondOperation);

    service.close();
    await store.close();
    await directory.delete(recursive: true);
  });

}
