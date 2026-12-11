import 'dart:convert';
import 'dart:io';

import 'package:ai_video_drama/data/offline_project_store.dart';
import 'package:http/http.dart' as http;

class ProjectSyncSummary {
  const ProjectSyncSummary({
    required this.appliedOperations,
    required this.conflicts,
    required this.receivedChanges,
    required this.cursor,
  });

  final int appliedOperations;
  final int conflicts;
  final int receivedChanges;
  final int cursor;
}

class ProjectSyncService {
  ProjectSyncService({
    required this.store,
    required this.baseUri,
    http.Client? client,
  }) : _client = client ?? http.Client();

  final OfflineProjectStore store;
  final Uri baseUri;
  final http.Client _client;

  Future<ProjectSyncSummary> synchronize({
    required String accessToken,
  }) async {
    var appliedOperations = 0;
    var conflicts = 0;
    final blockedProjectIds = (await store.conflictedOperations())
        .map((operation) => operation.projectId)
        .toSet();
    final headers = {
      'authorization': 'Bearer $accessToken',
      'content-type': 'application/json',
    };

    for (final operation in await store.pendingOperations()) {
      if (blockedProjectIds.contains(operation.projectId)) {
        continue;
      }
      final response = await _client.post(
        baseUri.resolve('/api/v1/sync/projects/operations'),
        headers: headers,
        body: jsonEncode(operation.toRequestJson()),
      );
      final responseBody = _decodeObject(response.body);

      if (response.statusCode == 409) {
        final detail = responseBody['detail'];
        final serverSnapshot = detail is Map<String, dynamic>
            ? Map<String, Object?>.from(
                (detail['server_project'] as Map<String, dynamic>?) ?? detail,
              )
            : <String, Object?>{'message': detail?.toString() ?? 'Version conflict'};
        await store.markConflict(
          operationId: operation.operationId,
          serverSnapshot: serverSnapshot,
        );
        conflicts += 1;
        blockedProjectIds.add(operation.projectId);
        continue;
      }

      if (response.statusCode != 200) {
        throw HttpException(
          'Project sync operation failed (${response.statusCode}): ${response.body}',
        );
      }

      await store.acknowledgeOperation(
        operationId: operation.operationId,
        appliedVersion: responseBody['applied_version'] as int,
      );
      appliedOperations += 1;
    }

    final cursor = await store.getCursor();
    final changesUri = baseUri
        .resolve('/api/v1/sync/projects/changes')
        .replace(queryParameters: {'after_cursor': cursor.toString()});
    final changesResponse = await _client.get(changesUri, headers: headers);
    if (changesResponse.statusCode != 200) {
      throw HttpException(
        'Project change feed failed (${changesResponse.statusCode}): ${changesResponse.body}',
      );
    }

    final changesBody = _decodeObject(changesResponse.body);
    final changes = changesBody['changes'] as List<dynamic>;
    var allChangesApplied = true;
    for (final rawChange in changes) {
      final change = Map<String, dynamic>.from(rawChange as Map);
      final snapshot = Map<String, Object?>.from(
        change['snapshot'] as Map<String, dynamic>,
      );
      final applied = await store.applyServerSnapshot(snapshot);
      if (!applied) {
        allChangesApplied = false;
      }
    }

    final nextCursor = changesBody['next_cursor'] as int;
    if (allChangesApplied) {
      await store.setCursor(nextCursor);
    }

    return ProjectSyncSummary(
      appliedOperations: appliedOperations,
      conflicts: conflicts,
      receivedChanges: changes.length,
      cursor: allChangesApplied ? nextCursor : cursor,
    );
  }

  Map<String, dynamic> _decodeObject(String body) {
    final decoded = jsonDecode(body);
    if (decoded is! Map<String, dynamic>) {
      throw const FormatException('Expected a JSON object from the sync API');
    }
    return decoded;
  }

  void close() => _client.close();
}
