import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:ai_video_drama/sync/sync_transport.dart';

class FakeAccessTokenProvider implements AccessTokenProvider {
  FakeAccessTokenProvider(this.tokens);

  final List<String?> tokens;
  int calls = 0;

  @override
  Future<String?> getAccessToken() async => tokens[calls++];

}

void main() {
  test('resolves a current token for every sync request', () async {
    final tokenProvider = FakeAccessTokenProvider(['first-token', 'refreshed-token']);
    final authorizationHeaders = <String>[];
    final client = MockClient((request) async {
      authorizationHeaders.add(request.headers['authorization']!);
      return http.Response('{"project_version": 2}', 200);
    });
    final transport = HttpSyncTransport(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: tokenProvider,
      client: client,
    );

    final firstVersion = await transport.sendOperation(
      projectId: 'project-1',
      operationId: 'operation-1',
      baseVersion: 1,
      changes: {'title': 'First'},
    );
    final secondVersion = await transport.sendOperation(
      projectId: 'project-1',
      operationId: 'operation-2',
      baseVersion: 2,
      changes: {'title': 'Second'},
    );

    expect(firstVersion, 2);
    expect(secondVersion, 2);
    expect(tokenProvider.calls, 2);
    expect(authorizationHeaders, [
      'Bearer first-token',
      'Bearer refreshed-token',
    ]);
  });

  test('does not send a request when no signed-in token is available', () async {
    final tokenProvider = FakeAccessTokenProvider([null]);
    var requestCount = 0;
    final client = MockClient((request) async {
      requestCount++;
      return http.Response('{"project_version": 2}', 200);
    });
    final transport = HttpSyncTransport(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: tokenProvider,
      client: client,
    );

    await expectLater(
      transport.sendOperation(
        projectId: 'project-1',
        operationId: 'operation-1',
        baseVersion: 1,
        changes: {'title': 'First'},
      ),
      throwsA(isA<UnauthenticatedSyncException>()),
    );
    expect(requestCount, 0);
  });

  test('rejects blank access tokens before making a request', () async {
    final tokenProvider = FakeAccessTokenProvider(['  ']);
    var requestCount = 0;
    final client = MockClient((request) async {
      requestCount++;
      return http.Response('{"project_version": 2}', 200);
    });
    final transport = HttpSyncTransport(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: tokenProvider,
      client: client,
    );

    await expectLater(
      transport.sendOperation(
        projectId: 'project-1',
        operationId: 'operation-1',
        baseVersion: 1,
        changes: {'title': 'First'},
      ),
      throwsA(isA<UnauthenticatedSyncException>()),
    );
    expect(requestCount, 0);
  });

  test('fetches paginated changes with cursor and current bearer token', () async {
    final tokenProvider = FakeAccessTokenProvider(['feed-token']);
    Uri? requestedUri;
    String? authorization;
    final client = MockClient((request) async {
      requestedUri = request.url;
      authorization = request.headers['authorization'];
      return http.Response(
        '{"changes":[{"cursor":9,"project_id":"project-1",'
        '"event_type":"project.updated","base_version":1,'
        '"project_version":2,"changes":{"title":"Remote"},'
        '"created_at":"2026-12-12T10:00:00Z"}],"next_cursor":9}',
        200,
      );
    });
    final transport = HttpSyncTransport(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: tokenProvider,
      client: client,
    );

    final page = await transport.fetchProjectChanges(
      afterCursor: 4,
      limit: 25,
    );

    expect(requestedUri!.path, '/api/v1/sync/projects/changes');
    expect(requestedUri!.queryParameters, {
      'after_cursor': '4',
      'limit': '25',
    });
    expect(authorization, 'Bearer feed-token');
    expect(page.nextCursor, 9);
    expect(page.changes.single.cursor, 9);
    expect(page.changes.single.changes['title'], 'Remote');
    expect(tokenProvider.calls, 1);
  });

  test('rejects malformed change-feed payloads', () async {
    final client = MockClient((request) async =>
        http.Response('{"changes":"not-a-list","next_cursor":1}', 200));
    final transport = HttpSyncTransport(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: FakeAccessTokenProvider(['feed-token']),
      client: client,
    );

    await expectLater(
      transport.fetchProjectChanges(afterCursor: 0),
      throwsA(isA<FormatException>()),
    );
  });
  test('fetches an authenticated project snapshot for conflict recovery', () async {
    final tokenProvider = FakeAccessTokenProvider(['project-token']);
    Uri? requestedUri;
    String? authorization;
    final client = MockClient((request) async {
      requestedUri = request.url;
      authorization = request.headers['authorization'];
      return http.Response(
        '{"id":"project-1","title":"Server title","premise":"Premise",'
        '"genre":"Drama","status":"active","version":7,'
        '"created_at":"2026-12-11T10:00:00Z",'
        '"updated_at":"2026-12-12T10:00:00Z"}',
        200,
      );
    });
    final transport = HttpSyncTransport(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: tokenProvider,
      client: client,
    );

    final project = await transport.fetchProject(
      ownerId: 'owner-1',
      projectId: 'project-1',
    );

    expect(requestedUri!.path, '/api/v1/projects/project-1');
    expect(authorization, 'Bearer project-token');
    expect(project.ownerId, 'owner-1');
    expect(project.projectId, 'project-1');
    expect(project.title, 'Server title');
    expect(project.premise, 'Premise');
    expect(project.genre, 'Drama');
    expect(project.status, 'active');
    expect(project.serverVersion, 7);
    expect(project.updatedAt, DateTime.utc(2026, 12, 12, 10));
  });

  test('surfaces a missing project distinctly during conflict recovery', () async {
    final client = MockClient((request) async => http.Response(
      '{"detail":"Project not found"}',
      404,
    ));
    final transport = HttpSyncTransport(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: FakeAccessTokenProvider(['project-token']),
      client: client,
    );

    await expectLater(
      transport.fetchProject(ownerId: 'owner-1', projectId: 'project-1'),
      throwsA(isA<ProjectNotFoundSyncException>()),
    );
  });

  test('rejects malformed project snapshots', () async {
    final client = MockClient((request) async =>
        http.Response('{"id":"project-1","title":"Missing version"}', 200));
    final transport = HttpSyncTransport(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: FakeAccessTokenProvider(['project-token']),
      client: client,
    );

    await expectLater(
      transport.fetchProject(ownerId: 'owner-1', projectId: 'project-1'),
      throwsA(isA<FormatException>()),
    );
  });


}
