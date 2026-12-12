import 'package:material_ui/material_ui.dart';

/// Presents explicit, mutually exclusive choices for resolving a project conflict.
///
/// The parent supplies the repository command. This widget never decides which
/// copy wins and never mutates project data itself.
class ProjectConflictResolutionPanel extends StatefulWidget {
  const ProjectConflictResolutionPanel({
    required this.onResolve,
    super.key,
  });

  final Future<void> Function({required bool keepLocalChanges}) onResolve;

  @override
  State<ProjectConflictResolutionPanel> createState() =>
      _ProjectConflictResolutionPanelState();
}

class _ProjectConflictResolutionPanelState
    extends State<ProjectConflictResolutionPanel> {
  bool _isResolving = false;
  String? _error;

  Future<void> _resolve(bool keepLocalChanges) async {
    if (_isResolving) return;
    setState(() {
      _isResolving = true;
      _error = null;
    });
    try {
      await widget.onResolve(keepLocalChanges: keepLocalChanges);
    } catch (error) {
      if (mounted) {
        setState(() => _error = 'Could not resolve conflict: $error');
      }
    } finally {
      if (mounted) {
        setState(() => _isResolving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Project changes conflict',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 8),
            const Text(
              'The server has a newer version. Choose how to continue. '
              'Your choice will be applied to the pending changes for this project.',
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed:
                    _isResolving ? null : () => _resolve(true),
                child: const Text('Keep my local changes'),
              ),
            ),
            const SizedBox(height: 8),
            SizedBox(
              width: double.infinity,
              child: OutlinedButton(
                onPressed:
                    _isResolving ? null : () => _resolve(false),
                child: const Text('Use server version'),
              ),
            ),
            if (_isResolving) ...[
              const SizedBox(height: 12),
              const LinearProgressIndicator(),
            ],
            if (_error case final error?) ...[
              const SizedBox(height: 12),
              Text(
                error,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
