import 'dart:convert';

import 'package:http/http.dart' as http;

class SyncConflictException implements Exception {
  const SyncConflictException(this.details);

  final Map<String, dynamic> details;

  @override
  String toString() => 'Sync conflict: $details';
}

abstract interface class SyncTransport {
  Future<int> sendOperation({
    required String projectId,
    required String operationId,
    required int baseVersion,
    required Map<String, Object?> changes,
  });
}

class HttpSyncTransport implements SyncTransport {
  HttpSyncTransport({
    required this.baseUri,
    required this.accessToken,
    http.Client? client,
  }) : _client = client ?? http.Client();

  final Uri baseUri;
  final String accessToken;
  final http.Client _client;

  @override
  Future<int> sendOperation({
    required String projectId,
    required String operationId,
    required int baseVersion,
    required Map<String, Object?> changes,
  }) async {
    final endpoint = baseUri.resolve(
      '/api/v1/sync/projects/$projectId/operations',
    );
    final response = await _client.post(
      endpoint,
      headers: {
        'authorization': 'Bearer $accessToken',
        'content-type': 'application/json',
      },
      body: jsonEncode({
        'operation_id': operationId,
        'base_version': baseVersion,
        'changes': changes,
      }),
    );

    if (response.statusCode == 409) {
      final decoded = jsonDecode(response.body);
      throw SyncConflictException(
        decoded is Map<String, dynamic>
            ? decoded
            : {'detail': response.body},
      );
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw StateError(
        'Sync request failed with HTTP ${response.statusCode}.',
      );
    }
    final decoded = jsonDecode(response.body);
    if (decoded is! Map<String, dynamic> ||
        decoded['project_version'] is! int) {
      throw StateError('Sync response did not contain a project version.');
    }
    return decoded['project_version'] as int;
  }

  void close() => _client.close();
}
