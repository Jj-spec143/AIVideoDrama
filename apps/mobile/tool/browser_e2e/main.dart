import 'dart:js_interop';

import 'package:web/web.dart' as web;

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
  final web.HTMLDivElement _domRoot =
      web.document.createElement('div') as web.HTMLDivElement;
  final Map<String, web.HTMLDivElement> _domValues = {};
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
    _mountDomHarness();
    _refresh();
  }

  void _mountDomHarness() {
    _domRoot
      ..id = 'browser-persistence-harness'
      ..setAttribute('data-testid', 'browser-persistence-harness')
      ..style.cssText = '''
        position: fixed;
        inset: 0;
        z-index: 2147483647;
        overflow: auto;
        box-sizing: border-box;
        padding: 24px;
        background: white;
        color: #171717;
        font: 16px/1.5 sans-serif;
      ''';

    final heading = web.document.createElement('h1') as web.HTMLHeadingElement
      ..textContent = 'Browser persistence acceptance';
    _domRoot.append(heading);

    _addValue('selected-owner', 'Selected owner: loading');
    _addValue('project-title', 'Project title: loading');
    _addValue('pending-count', 'Pending operations: loading');
    _addValue('sync-cursor', 'Sync cursor: loading');
    _addValue('harness-error', '');

    _addButton('switch-owner-a', 'Switch to Account A',
        () => _switchOwner(_ownerA));
    _addButton('switch-owner-b', 'Switch to Account B',
        () => _switchOwner(_ownerB));
    _addButton('create-offline-edit', 'Create offline edit for Account A',
        _createOfflineEdit);
    _addButton('refresh-stored-data', 'Refresh stored data', _refresh);

    web.document.body!.append(_domRoot);
  }

  void _addValue(String testId, String initialText) {
    final element = web.document.createElement('div') as web.HTMLDivElement
      ..setAttribute('data-testid', testId)
      ..textContent = initialText;
    _domValues[testId] = element;
    _domRoot.append(element);
  }

  void _addButton(String testId, String label, void Function() onPressed) {
    final button = web.document.createElement('button') as web.HTMLButtonElement
      ..setAttribute('data-testid', testId)
      ..textContent = label
      ..style.cssText =
          'margin: 12px 12px 12px 0; padding: 10px 14px; cursor: pointer;';
    button.addEventListener('click', ((web.Event _) { onPressed(); }).toJS);
    _domRoot.append(button);
  }

  void _renderDom() {
    _domValues['selected-owner']?.textContent = 'Selected owner: $_selectedOwner';
    _domValues['project-title']?.textContent =
        'Project title: ${_project?.title ?? 'not found'}';
    _domValues['pending-count']?.textContent = 'Pending operations: $_pendingCount';
    _domValues['sync-cursor']?.textContent = 'Sync cursor: $_cursor';
    _domValues['harness-error']?.textContent =
        _error == null ? '' : 'Harness error: $_error';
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
      _renderDom();
    } catch (error) {
      if (!mounted) return;
      setState(() => _error = error.toString());
      _renderDom();
    }
  }

  Future<void> _switchOwner(String owner) async {
    setState(() => _selectedOwner = owner);
    _renderDom();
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
      _renderDom();
    }
  }

  @override
  Widget build(BuildContext context) => const SizedBox.shrink();
}
