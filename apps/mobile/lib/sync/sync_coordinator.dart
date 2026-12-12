import 'change_feed_sync_runner.dart';
import 'outbox_sync_runner.dart';
import 'project_workspace_dependencies.dart';

enum SyncCoordinatorStatus {
  idle,
  syncing,
  complete,
  failed,
}

class SyncCycleResult {
  const SyncCycleResult({
    required this.pull,
    required this.push,
  });

  final ChangeFeedSyncResult pull;
  final SyncRunResult push;
}

/// Runs one owner-scoped synchronization cycle.
///
/// Pull is deliberately completed before pushing queued edits. If pulling
/// fails, no queued write is sent; the caller can expose the failure and let
/// the user retry without advancing the local cursor or silently pushing
/// against an outdated view.
class SyncCoordinator implements ProjectWorkspaceSync {
  SyncCoordinator({
    required ChangeFeedSyncRunner changeFeedRunner,
    required OutboxSyncRunner outboxRunner,
  })  : _changeFeedRunner = changeFeedRunner,
        _outboxRunner = outboxRunner;

  final ChangeFeedSyncRunner _changeFeedRunner;
  final OutboxSyncRunner _outboxRunner;

  SyncCoordinatorStatus _status = SyncCoordinatorStatus.idle;
  Object? _lastError;
  bool _running = false;

  SyncCoordinatorStatus get status => _status;
  Object? get lastError => _lastError;

  @override
  Future<SyncCycleResult> runOnce(String ownerId) async {
    if (_running) {
      throw StateError('A synchronization cycle is already running.');
    }
    if (ownerId.trim().isEmpty) {
      throw ArgumentError.value(ownerId, 'ownerId', 'Must not be blank.');
    }

    _running = true;
    _status = SyncCoordinatorStatus.syncing;
    _lastError = null;
    try {
      final pull = await _changeFeedRunner.runOnce(ownerId);
      final push = await _outboxRunner.runOnce(ownerId);
      _status = SyncCoordinatorStatus.complete;
      return SyncCycleResult(pull: pull, push: push);
    } catch (error) {
      _lastError = error;
      _status = SyncCoordinatorStatus.failed;
      rethrow;
    } finally {
      _running = false;
    }
  }
}
