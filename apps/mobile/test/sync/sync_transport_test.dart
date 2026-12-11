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
}
