import 'local_project_snapshot.dart';
import 'outbox_operation.dart';
import 'sync_cycle_result.dart';

/// Narrow dependency contracts for the project workspace presentation layer.
///
/// The concrete repositories remain covered by their own SQLite/transport
/// tests. Widget tests can use deterministic fakes without coupling Flutter's
/// fake-async scheduler to SQLite FFI's real asynchronous event loop.
abstract interface class ProjectWorkspaceRepository {
  Future<List<LocalProjectSnapshot>> getProjects(String ownerId);

  Future<OutboxOperation> updateProjectTitle({
    required String ownerId,
    required String projectId,
    required String operationId,
    required String title,
    required DateTime createdAt,
  });
}

abstract interface class ProjectWorkspaceOutbox {
  Future<List<OutboxOperation>> pendingForOwner(String ownerId);
}

abstract interface class ProjectWorkspaceSync {
  Future<SyncCycleResult> runOnce(String ownerId);
}

abstract interface class ProjectWorkspaceConflictResolver {
  Future<LocalProjectSnapshot> resolve({
    required String ownerId,
    required String projectId,
    required bool keepLocalChanges,
  });
}
