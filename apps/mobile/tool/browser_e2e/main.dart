import 'package:material_ui/material_ui.dart';

import 'package:ai_video_drama/sync/local_project_snapshot.dart';
import 'package:ai_video_drama/sync/outbox_store.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const BrowserPersistenceHarness());
}

class BrowserPersistenceHarness extends StatelessWidget {
  const BrowserPersistenceHarness({super.key});

  @override
  Widget build(BuildContext context) {
    return const MaterialApp(
      title: 'AI Drama browser persistence acceptance',
      home: BrowserPersistencePage(),
    );
  }
}

class BrowserPersistencePage extends StatefulWidget {
  const BrowserPersistencePage({super.key});

  @override
  State<BrowserPersistencePage> createState() => _BrowserPersistencePageState();
}

class _BrowserPersistencePageState extends State<BrowserPersistencePage> {
  static const _ownerA = 'browser-e2e-account-a';
  static const _ownerB = 'browser-e2e-account-b';
  static const _projectId = 'browser-e2e-project';

  late final Future<OutboxStore> _storeFuture = _openStore();
  String _selectedOwner = _ownerA;
  LocalProjectSnapshot? _project;
  int _pendingCount = 0;
  int _cursor = 0;
  String? _error;

  Future<OutboxStore> _openStore() async {
    final store = await OutboxStore.open();
    final now = DateTime.now().toUtc();
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: _ownerA,
        projectId: _projectId,
        title: 'Account A baseline',
        serverVersion: 3,
        updatedAt: now,
      ),
    );
    await store.cacheProjectIfAbsent(
      LocalProjectSnapshot(
        ownerId: _ownerB,
        projectId: _projectId,
        title: 'Account B private project',
        serverVersion: 8,
        updatedAt: now,
      ),
    );
    await store.saveCursor(_ownerA, 17);
    await store.saveCursor(_ownerB, 29);
    return store;
  }

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    try {
      final store = await _storeFuture;
      final project = await store.projectForOwner(_selectedOwner, _projectId);
      final pending = await store.pendingForOwner(_selectedOwner);
      final cursor = await store.cursorForOwner(_selectedOwner);
      if (!mounted) return;
      setState(() {
        _project = project;
        _pendingCount = pending.length;
        _cursor = cursor;
        _error = null;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() => _error = error.toString());
    }
  }

  Future<void> _switchOwner(String owner) async {
    setState(() => _selectedOwner = owner);
    await _refresh();
  }

  Future<void> _createOfflineEdit() async {
    try {
      final store = await _storeFuture;
      await store.editProjectOffline(
        ownerId: _ownerA,
        projectId: _projectId,
        operationId: 'browser-e2e-account-a-edit-1',
        title: 'Account A offline edit survived reload',
        createdAt: DateTime.utc(2026, 12, 12),
      );
      await _refresh();
    } catch (error) {
      if (!mounted) return;
      setState(() => _error = error.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Browser persistence acceptance')),
      body: FutureBuilder<OutboxStore>(
        future: _storeFuture,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return Center(child: Text('Harness error: ${snapshot.error}'));
          }
          return Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Selected owner: $_selectedOwner',
                    key: const ValueKey('selected-owner')),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 12,
                  children: [
                    ElevatedButton(
                      onPressed: () => _switchOwner(_ownerA),
                      child: const Text('Switch to Account A'),
                    ),
                    ElevatedButton(
                      onPressed: () => _switchOwner(_ownerB),
                      child: const Text('Switch to Account B'),
                    ),
                    ElevatedButton(
                      onPressed: _createOfflineEdit,
                      child: const Text('Create offline edit for Account A'),
                    ),
                    ElevatedButton(
                      onPressed: _refresh,
                      child: const Text('Refresh stored data'),
                    ),
                  ],
                ),
                const SizedBox(height: 24),
                Text('Project title: ${_project?.title ?? 'not found'}',
                    key: const ValueKey('project-title')),
                Text('Pending operations: $_pendingCount',
                    key: const ValueKey('pending-count')),
                Text('Sync cursor: $_cursor',
                    key: const ValueKey('sync-cursor')),
                if (_error != null)
                  Text('Error: $_error', key: const ValueKey('harness-error')),
              ],
            ),
          );
        },
      ),
    );
  }
}
