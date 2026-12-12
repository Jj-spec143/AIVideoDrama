import 'dart:convert';

import 'package:http/http.dart' as http;

import 'local_project_snapshot.dart';
import 'project_change.dart';

class SyncConflictException implements Exception {
  const SyncConflictException(this.details);

  final Map<String, dynamic> details;

  @override
  String toString() => 'Sync conflict: $details';
}

class ProjectNotFoundSyncException implements Exception {
  const ProjectNotFoundSyncException(this.projectId);

  final String projectId;

  @override
  String toString() => 'Project $projectId was not found.';
}

class UnauthenticatedSyncException implements Exception {
  const UnauthenticatedSyncException();

  @override
  String toString() => 'A valid signed-in session is required to sync.';
}

/// Supplies a current access token for each request.
abstract interface class AccessTokenProvider {
  Future<String?> getAccessToken();
}

abstract interface class SyncTransport {
  Future<int> sendOperation({
    required String projectId,
    required String operationId,
    required int baseVersion,
    required Map<String, Object?> changes,
  });
}

abstract interface class ProjectListTransport {
  Future<List<LocalProjectSnapshot>> fetchProjects({
    required String ownerId,
    int offset = 0,
    int limit = 50,
  });
}

abstract interface class ProjectSnapshotTransport {
  Future<LocalProjectSnapshot> fetchProject({
    required String ownerId,
    required String projectId,
  });
}

abstract interface class ProjectChangesTransport {
  Future<ProjectChangesPage> fetchProjectChanges({
    required int afterCursor,
    int limit = 100,
  });
}

class HttpSyncTransport implements SyncTransport, ProjectChangesTransport, ProjectSnapshotTransport, ProjectListTransport {
  HttpSyncTransport({
    required this.baseUri,
    required this.tokenProvider,
    http.Client? client,
  }) : _client = client ?? http.Client();

  final Uri baseUri;
  final AccessTokenProvider tokenProvider;
  final http.Client _client;

  Future<Map<String, String>> _authenticatedHeaders() async {
    final accessToken = await tokenProvider.getAccessToken();
    if (accessToken == null || accessToken.trim().isEmpty) {
      throw const UnauthenticatedSyncException();
    }
    return {
      'authorization': 'Bearer ${accessToken.trim()}',
      'content-type': 'application/json',
    };
  }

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
      headers: await _authenticatedHeaders(),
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

  @override
  Future<ProjectChangesPage> fetchProjectChanges({
    required int afterCursor,
    int limit = 100,
  }) async {
    if (afterCursor < 0 || limit < 1 || limit > 500) {
      throw ArgumentError('Invalid project change-feed pagination arguments.');
    }
    final endpoint = baseUri.resolve('/api/v1/sync/projects/changes').replace(
      queryParameters: {
        'after_cursor': '$afterCursor',
        'limit': '$limit',
      },
    );
    final response = await _client.get(
      endpoint,
      headers: await _authenticatedHeaders(),
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw StateError(
        'Change-feed request failed with HTTP ${response.statusCode}.',
      );
    }
    final decoded = jsonDecode(response.body);
    if (decoded is! Map<String, dynamic>) {
      throw const FormatException('Change-feed response must be a JSON object.');
    }
    return ProjectChangesPage.fromJson(decoded);
  }


  @override
  Future<List<LocalProjectSnapshot>> fetchProjects({
    required String ownerId,
    int offset = 0,
    int limit = 50,
  }) async {
    if (ownerId.trim().isEmpty || offset < 0 || limit < 1 || limit > 100) {
      throw ArgumentError('Invalid project-list request arguments.');
    }
    final endpoint = baseUri.resolve('/api/v1/projects').replace(
      queryParameters: {'offset': '$offset', 'limit': '$limit'},
    );
    final response = await _client.get(
      endpoint,
      headers: await _authenticatedHeaders(),
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw StateError('Project-list request failed with HTTP ${response.statusCode}.');
    }
    final decoded = jsonDecode(response.body);
    if (decoded is! List) {
      throw const FormatException('Project-list response must be a JSON array.');
    }
    return decoded.map((item) {
      if (item is! Map<String, dynamic>) {
        throw const FormatException('Project-list entries must be JSON objects.');
      }
      return _snapshotFromJson(item, ownerId: ownerId);
    }).toList(growable: false);
  }

  LocalProjectSnapshot _snapshotFromJson(
    Map<String, dynamic> decoded, {
    required String ownerId,
    String? expectedProjectId,
  }) {
    final id = decoded['id'];
    final title = decoded['title'];
    final premise = decoded['premise'];
    final genre = decoded['genre'];
    final status = decoded['status'];
    final version = decoded['version'];
    final updatedAtValue = decoded['updated_at'];
    if (id is! String ||
        (expectedProjectId != null && id != expectedProjectId) ||
        title is! String ||
        title.trim().isEmpty ||
        (premise != null && premise is! String) ||
        (genre != null && genre is! String) ||
        status is! String ||
        version is! int ||
        version < 1 ||
        updatedAtValue is! String) {
      throw const FormatException('Project response is missing valid fields.');
    }
    final updatedAt = DateTime.tryParse(updatedAtValue);
    if (updatedAt == null) {
      throw const FormatException('Project updated_at timestamp is invalid.');
    }
    return LocalProjectSnapshot(
      ownerId: ownerId,
      projectId: id,
      title: title,
      premise: premise as String?,
      genre: genre as String?,
      status: status,
      serverVersion: version,
      updatedAt: updatedAt.toUtc(),
    );
  }

  @override
  Future<LocalProjectSnapshot> fetchProject({
    required String ownerId,
    required String projectId,
  }) async {
    if (ownerId.trim().isEmpty || projectId.trim().isEmpty) {
      throw ArgumentError('Owner and project IDs must not be blank.');
    }
    final endpoint = baseUri.resolve('/api/v1/projects/$projectId');
    final response = await _client.get(
      endpoint,
      headers: await _authenticatedHeaders(),
    );
    if (response.statusCode == 404) {
      throw ProjectNotFoundSyncException(projectId);
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw StateError(
        'Project fetch failed with HTTP ${response.statusCode}.',
      );
    }

    final decoded = jsonDecode(response.body);
    if (decoded is! Map<String, dynamic>) {
      throw const FormatException('Project response must be a JSON object.');
    }
    return _snapshotFromJson(
      decoded,
      ownerId: ownerId,
      expectedProjectId: projectId,
    );
  }

  void close() => _client.close();
}
