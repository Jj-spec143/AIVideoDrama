import 'local_project_snapshot.dart';
import 'outbox_store.dart';
import 'project_workspace_dependencies.dart';
import 'sync_transport.dart';

/// Coordinates remote snapshot retrieval with the durable local conflict resolver.
///
/// A fresh server snapshot is fetched for every user decision. If retrieval
/// fails (including expired authentication or a deleted project), the outbox
/// remains untouched so the user can retry or handle the error explicitly.
class ProjectConflictRepository implements ProjectWorkspaceConflictResolver {
  const ProjectConflictRepository({
    required OutboxStore store,
    required ProjectSnapshotTransport transport,
  })  : _store = store,
        _transport = transport;

  final OutboxStore _store;
  final ProjectSnapshotTransport _transport;

  @override
  Future<LocalProjectSnapshot> resolve({
    required String ownerId,
    required String projectId,
    required bool keepLocalChanges,
  }) async {
    final serverProject = await _transport.fetchProject(
      ownerId: ownerId,
      projectId: projectId,
    );
    if (serverProject.ownerId != ownerId ||
        serverProject.projectId != projectId) {
      throw const FormatException(
        'Fetched project snapshot does not match the requested owner/project.',
      );
    }
    await _store.resolveProjectConflict(
      ownerId: ownerId,
      projectId: projectId,
      serverProject: serverProject,
      keepLocalChanges: keepLocalChanges,
    );
    return serverProject;
  }
}
