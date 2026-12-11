import 'outbox_store.dart';
import 'project_change.dart';
import 'sync_transport.dart';

class ChangeFeedSyncResult {
  const ChangeFeedSyncResult({
    required this.appliedChanges,
    required this.cursor,
  });

  final int appliedChanges;
  final int cursor;
}

class ChangeFeedSyncRunner {
  const ChangeFeedSyncRunner({
    required OutboxStore store,
    required ProjectChangesTransport transport,
  })  : _store = store,
        _transport = transport;

  final OutboxStore _store;
  final ProjectChangesTransport _transport;

  Future<ChangeFeedSyncResult> runOnce(String ownerId) async {
    final cursor = await _store.cursorForOwner(ownerId);
    final page = await _transport.fetchProjectChanges(afterCursor: cursor);
    await _store.applyChangePage(
      ownerId: ownerId,
      afterCursor: cursor,
      page: page,
    );
    return ChangeFeedSyncResult(
      appliedChanges: page.changes.length,
      cursor: page.nextCursor,
    );
  }
}
