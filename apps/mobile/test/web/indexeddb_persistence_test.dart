import 'package:flutter_test/flutter_test.dart';

import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';

void main() {
  test('IndexedDB-backed project, outbox, cursor and owner partition survive reopen',
      () async {
    // Use isolated keys because the browser database intentionally survives
    // test runs on the same origin.
    final ownerA = 'browser-owner-a-${DateTime.now().microsecondsSinceEpoch}';
    final ownerB = '$ownerA-b';
    const projectId = 'indexeddb-reopen-project';
    final now = DateTime.now().toUtc();

    final firstSession = await OutboxStore.open();
    await firstSession.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: ownerA,
        projectId: projectId,
        title: 'Before offline edit',
        serverVersion: 4,
        updatedAt: now,
      ),
    );
    await firstSession.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: ownerB,
        projectId: projectId,
        title: 'Other account project',
        serverVersion: 2,
        updatedAt: now,
      ),
    );
    final operation = await firstSession.editProjectOffline(
      ownerId: ownerA,
      projectId: projectId,
      operationId: '$ownerA-edit-1',
      title: 'Edited while offline',
      createdAt: now,
    );
    await firstSession.saveCursor(ownerA, 27);
    await firstSession.close();

    // Reopening the named web database exercises its IndexedDB-backed image,
    // not an in-memory SQLite database.
    final restoredSession = await OutboxStore.open();
    addTearDown(restoredSession.close);

    final restoredProject =
        await restoredSession.projectForOwner(ownerA, projectId);
    expect(restoredProject, isNotNull);
    expect(restoredProject!.title, 'Edited while offline');
    expect(restoredProject.serverVersion, 4);

    final pending = await restoredSession.pendingForOwner(ownerA);
    expect(pending, hasLength(1));
    expect(pending.single.operationId, operation.operationId);
    expect(pending.single.baseVersion, 4);
    expect(pending.single.changes['title'], 'Edited while offline');
    expect(await restoredSession.cursorForOwner(ownerA), 27);

    expect(await restoredSession.projectsForOwner(ownerB), hasLength(1));
    expect(await restoredSession.pendingForOwner(ownerB), isEmpty);
  });
}
