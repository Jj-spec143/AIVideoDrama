import 'change_feed_sync_runner.dart';
import 'outbox_sync_runner.dart';

class SyncCycleResult {
  const SyncCycleResult({
    required this.pull,
    required this.push,
  });

  final ChangeFeedSyncResult pull;
  final SyncRunResult push;
}
