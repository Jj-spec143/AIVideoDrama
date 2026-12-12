import 'dart:math';

import 'package:material_ui/material_ui.dart';

import 'local_project_snapshot.dart';
import 'project_conflict_resolution_panel.dart';
import 'project_workspace_dependencies.dart';

/// Project list and manual synchronization surface for an authenticated session.
///
/// The application supplies the signed-in owner and already-configured sync
/// services. Session construction stays outside the presentation layer.
class ProjectWorkspaceScreen extends StatefulWidget {
  const ProjectWorkspaceScreen({
    required this.ownerId,
    required this.repository,
    required this.outboxStore,
    required this.syncCoordinator,
    required this.conflictRepository,
    this.onSignOut,
    super.key,
  });

  final String ownerId;
  final ProjectWorkspaceRepository repository;
  final ProjectWorkspaceOutbox outboxStore;
  final ProjectWorkspaceSync syncCoordinator;
  final ProjectWorkspaceConflictResolver conflictRepository;
  final Future<void> Function()? onSignOut;

  @override
  State<ProjectWorkspaceScreen> createState() => _ProjectWorkspaceScreenState();
}

class _ProjectWorkspaceScreenState extends State<ProjectWorkspaceScreen> {
  List<LocalProjectSnapshot> _projects = const [];
  Set<String> _conflictedProjectIds = {};
  bool _loading = true;
  bool _syncing = false;
  String? _error;
  String? _syncMessage;

  String _newOperationId() {
    final bytes = List<int>.generate(16, (_) => Random.secure().nextInt(256));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    final hex = bytes.map((byte) => byte.toRadixString(16).padLeft(2, '0')).join();
    return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-'
        '${hex.substring(12, 16)}-${hex.substring(16, 20)}-'
        '${hex.substring(20)}';
  }

  @override
  void initState() {
    super.initState();
    _loadProjects();
  }

  Future<void> _loadProjects() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final projects = await widget.repository.getProjects(widget.ownerId);
      final pending = await widget.outboxStore.pendingForOwner(widget.ownerId);
      final conflicts = pending
          .where(
            (operation) =>
                operation.lastError?.startsWith('Sync conflict:') ?? false,
          )
          .map((operation) => operation.projectId)
          .toSet();
      if (!mounted) return;
      setState(() {
        _projects = projects;
        _conflictedProjectIds = conflicts;
      });
    } catch (error) {
      if (mounted) setState(() => _error = 'Could not load projects: $error');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _syncNow() async {
    if (_syncing) return;
    setState(() {
      _syncing = true;
      _syncMessage = null;
      _error = null;
    });
    try {
      final result = await widget.syncCoordinator.runOnce(widget.ownerId);
      if (mounted) {
        setState(() {
          _syncMessage = 'Synced: ${result.push.acknowledged} changes uploaded, '
              '${result.push.conflicts} conflicts, '
              '${result.push.failed} retries needed.';
        });
      }
      await _loadProjects();
    } catch (error) {
      // Refresh cached projects first: _loadProjects clears stale errors when
      // it starts, so publish the sync failure only after that refresh.
      await _loadProjects();
      if (mounted) {
        setState(() => _error = 'Sync did not complete: $error');
      }
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  Future<void> _editTitle(LocalProjectSnapshot project) async {
    var editedTitle = project.title;
    final title = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Rename project'),
        content: TextFormField(
          initialValue: project.title,
          autofocus: true,
          onChanged: (value) => editedTitle = value,
          textCapitalization: TextCapitalization.sentences,
          decoration: const InputDecoration(labelText: 'Project title'),
          onFieldSubmitted: (value) => Navigator.of(context).pop(value),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(editedTitle),
            child: const Text('Save'),
          ),
        ],
      ),
    );
    if (title == null || title.trim().isEmpty || !mounted) return;

    try {
      await widget.repository.updateProjectTitle(
        ownerId: widget.ownerId,
        projectId: project.projectId,
        operationId: _newOperationId(),
        title: title,
        createdAt: DateTime.now().toUtc(),
      );
      await _loadProjects();
    } catch (error) {
      if (mounted) {
        setState(() => _error = 'Could not save the title offline: $error');
      }
    }
  }

  Future<void> _resolveConflict(
    LocalProjectSnapshot project, {
    required bool keepLocalChanges,
  }) async {
    await widget.conflictRepository.resolve(
      ownerId: widget.ownerId,
      projectId: project.projectId,
      keepLocalChanges: keepLocalChanges,
    );
    await _loadProjects();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Your projects'),
        actions: [
          IconButton(
            tooltip: 'Refresh projects',
            onPressed: _loading ? null : _loadProjects,
            icon: const Icon(Icons.refresh),
          ),
          if (widget.onSignOut != null)
            IconButton(
              tooltip: 'Sign out',
              onPressed: widget.onSignOut,
              icon: const Icon(Icons.logout),
            ),
          IconButton(
            tooltip: 'Sync now',
            onPressed: _syncing ? null : _syncNow,
            icon: _syncing
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.sync),
          ),
        ],
      ),
      body: SafeArea(
        child: _loading && _projects.isEmpty
            ? const Center(child: CircularProgressIndicator())
            : RefreshIndicator(
                onRefresh: _loadProjects,
                child: ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    Card(
                      child: ListTile(
                        leading: Icon(
                          _syncing ? Icons.sync : Icons.cloud_done_outlined,
                        ),
                        title: Text(
                          _syncing
                              ? 'Syncing changes'
                              : 'Offline-first workspace',
                        ),
                        subtitle: Text(
                          _syncMessage ??
                              'Edits are saved locally and queued for synchronization.',
                        ),
                      ),
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 8),
                      Material(
                        color: Theme.of(context).colorScheme.errorContainer,
                        borderRadius: BorderRadius.circular(12),
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Text(_error!),
                        ),
                      ),
                    ],
                    const SizedBox(height: 16),
                    Text(
                      'Projects',
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    const SizedBox(height: 8),
                    if (_projects.isEmpty)
                      const Card(
                        child: Padding(
                          padding: EdgeInsets.all(24),
                          child: Text(
                            'No projects are available yet. Project creation is not part of this sync slice.',
                          ),
                        ),
                      ),
                    for (final project in _projects) ...[
                      Card(
                        child: ListTile(
                          leading: const Icon(Icons.movie_outlined),
                          title: Text(project.title),
                          subtitle: Text(
                            '${project.status} · version ${project.serverVersion}',
                          ),
                          trailing: IconButton(
                            tooltip: 'Rename ${project.title}',
                            onPressed: () => _editTitle(project),
                            icon: const Icon(Icons.edit_outlined),
                          ),
                        ),
                      ),
                      if (_conflictedProjectIds.contains(project.projectId)) ...[
                        const SizedBox(height: 8),
                        ProjectConflictResolutionPanel(
                          onResolve: ({required keepLocalChanges}) =>
                              _resolveConflict(
                            project,
                            keepLocalChanges: keepLocalChanges,
                          ),
                        ),
                      ],
                    ],
                    if (_loading && _projects.isNotEmpty)
                      const Padding(
                        padding: EdgeInsets.all(16),
                        child: Center(child: CircularProgressIndicator()),
                      ),
                  ],
                ),
              ),
      ),
    );
  }
}
