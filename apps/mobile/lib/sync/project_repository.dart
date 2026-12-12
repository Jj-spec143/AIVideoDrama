import 'package:http/http.dart' as http;

import 'local_project_snapshot.dart';
import 'outbox_operation.dart';
import 'outbox_store.dart';
import 'project_workspace_dependencies.dart';
import 'sync_transport.dart';

/// Offline-first project read repository.
///
/// The local SQLite cache is returned immediately when available. A successful
/// remote read seeds missing cache rows; existing local rows are not overwritten
/// because they may contain optimistic edits awaiting change-feed reconciliation.
class ProjectRepository implements ProjectWorkspaceRepository {
  const ProjectRepository({
    required OutboxStore store,
    required ProjectListTransport transport,
  })  : _store = store,
        _transport = transport;

  final OutboxStore _store;
  final ProjectListTransport _transport;

  @override
  Future<List<LocalProjectSnapshot>> getProjects(String ownerId) async {
    if (ownerId.trim().isEmpty) {
      throw ArgumentError.value(ownerId, 'ownerId', 'Must not be blank.');
    }
    final cached = await _store.projectsForOwner(ownerId);
    try {
      final remote = await _transport.fetchProjects(ownerId: ownerId);
      for (final project in remote) {
        if (project.ownerId != ownerId) {
          throw const FormatException('Remote project belongs to a different owner.');
        }
        await _store.cacheProjectIfAbsent(project);
      }
      return await _store.projectsForOwner(ownerId);
    } on http.ClientException {
      if (cached.isNotEmpty) return cached;
      rethrow;
    }
  }

  /// Applies an optimistic title edit and enqueues it atomically for sync.
  ///
  /// The caller supplies a stable operation ID so retries of the same user
  /// action are idempotent across app restarts.
  @override
  Future<OutboxOperation> updateProjectTitle({
    required String ownerId,
    required String projectId,
    required String operationId,
    required String title,
    required DateTime createdAt,
  }) async {
    if (ownerId.trim().isEmpty ||
        projectId.trim().isEmpty ||
        operationId.trim().isEmpty) {
      throw ArgumentError('Owner, project, and operation IDs must not be blank.');
    }
    if (title.trim().isEmpty) {
      throw ArgumentError.value(title, 'title', 'Must not be blank.');
    }
    return _store.editProjectOffline(
      ownerId: ownerId,
      projectId: projectId,
      operationId: operationId,
      title: title.trim(),
      createdAt: createdAt,
    );
  }

  Future<void> cacheRemoteProjects(String ownerId) async {
    if (ownerId.trim().isEmpty) {
      throw ArgumentError.value(ownerId, 'ownerId', 'Must not be blank.');
    }
    final remote = await _transport.fetchProjects(ownerId: ownerId);
    for (final project in remote) {
      if (project.ownerId != ownerId) {
        throw const FormatException('Remote project belongs to a different owner.');
      }
      await _store.cacheProjectIfAbsent(project);
    }
  }
}
