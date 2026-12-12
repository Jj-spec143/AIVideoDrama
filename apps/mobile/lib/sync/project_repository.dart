import 'package:http/http.dart' as http;

import 'local_project_snapshot.dart';
import 'outbox_store.dart';
import 'sync_transport.dart';

/// Offline-first project read repository.
///
/// The local SQLite cache is returned immediately when available. A successful
/// remote read seeds missing cache rows; existing local rows are not overwritten
/// because they may contain optimistic edits awaiting change-feed reconciliation.
class ProjectRepository {
  const ProjectRepository({
    required OutboxStore store,
    required ProjectListTransport transport,
  })  : _store = store,
        _transport = transport;

  final OutboxStore _store;
  final ProjectListTransport _transport;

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
