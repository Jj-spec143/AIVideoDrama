import 'outbox_store.dart';
import 'sync_transport.dart';

class SyncRunResult {
  const SyncRunResult({
    required this.acknowledged,
    required this.conflicts,
    required this.failed,
  });

  final int acknowledged;
  final int conflicts;
  final int failed;
}

class OutboxSyncRunner {
  const OutboxSyncRunner({
    required OutboxStore store,
    required SyncTransport transport,
  })  : _store = store,
        _transport = transport;

  final OutboxStore _store;
  final SyncTransport _transport;

  Future<SyncRunResult> runOnce(String ownerId) async {
    final pending = await _store.pendingForOwner(ownerId);
    var acknowledged = 0;
    var conflicts = 0;
    var failed = 0;
    final blockedProjects = <String>{};

    for (final operation in pending) {
      if (blockedProjects.contains(operation.projectId)) {
        continue;
      }
      try {
        final projectVersion = await _transport.sendOperation(
          projectId: operation.projectId,
          operationId: operation.operationId,
          baseVersion: operation.baseVersion,
          changes: operation.changes,
        );
        await _store.acknowledge(
          operation.operationId,
          projectVersion: projectVersion,
        );
        acknowledged++;
      } on SyncConflictException catch (error) {
        await _store.recordAttempt(
          operation.operationId,
          error: error.toString(),
        );
        conflicts++;
        blockedProjects.add(operation.projectId);
      } catch (error) {
        await _store.recordAttempt(
          operation.operationId,
          error: error.toString(),
        );
        failed++;
        blockedProjects.add(operation.projectId);
      }
    }

    return SyncRunResult(
      acknowledged: acknowledged,
      conflicts: conflicts,
      failed: failed,
    );
  }
}
