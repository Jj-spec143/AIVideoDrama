import 'package:firebase_auth/firebase_auth.dart';
import 'package:material_ui/material_ui.dart';

import 'firebase_session.dart';
import '../sync/change_feed_sync_runner.dart';
import '../sync/outbox_store.dart';
import '../sync/outbox_sync_runner.dart';
import '../sync/project_conflict_repository.dart';
import '../sync/project_repository.dart';
import '../sync/project_workspace_screen.dart';
import '../sync/sync_coordinator.dart';
import '../sync/sync_transport.dart';

/// Initializes Firebase without making an unconfigured build crash at startup.
/// The Firebase UID is the only owner partition key passed to the workspace.
class AppSessionGate extends StatefulWidget {
  const AppSessionGate({super.key});

  @override
  State<AppSessionGate> createState() => _AppSessionGateState();
}

class _AppSessionGateState extends State<AppSessionGate> {
  late final Future<FirebaseSession> _session = FirebaseSession.initialize();

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<FirebaseSession>(
      future: _session,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const _StatusScreen(
            title: 'Starting AI Drama Studio',
            message: 'Restoring your secure sign-in session…',
            loading: true,
          );
        }
        if (snapshot.hasError || !snapshot.hasData) {
          return _StatusScreen(
            title: 'Firebase setup required',
            message: snapshot.error?.toString() ??
                'Firebase could not be initialized. Check platform client configuration.',
          );
        }
        final session = snapshot.requireData;
        return StreamBuilder<User?>(
          stream: session.userChanges,
          initialData: session.currentUser,
          builder: (context, userSnapshot) {
            if (userSnapshot.connectionState == ConnectionState.waiting &&
                !userSnapshot.hasData) {
              return const _StatusScreen(
                title: 'Restoring your session',
                message: 'Checking your saved account…',
                loading: true,
              );
            }
            final user = userSnapshot.data;
            if (user == null) return _SignInScreen(session: session);
            return _WorkspaceBootstrap(
              key: ValueKey(user.uid),
              session: session,
              user: user,
            );
          },
        );
      },
    );
  }
}

class _SignInScreen extends StatefulWidget {
  const _SignInScreen({required this.session});
  final FirebaseSession session;

  @override
  State<_SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<_SignInScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _creatingAccount = false;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _run(Future<Object?> Function() action) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
    } on FirebaseAuthException catch (error) {
      if (mounted) setState(() => _error = error.message ?? error.code);
    } catch (error) {
      if (mounted) setState(() => _error = 'Sign-in failed: $error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _submitEmail() async {
    if (_email.text.trim().isEmpty || _password.text.isEmpty) {
      setState(() => _error = 'Enter your email and password.');
      return;
    }
    await _run(() => _creatingAccount
        ? widget.session.createEmailAccount(
            email: _email.text,
            password: _password.text,
          )
        : widget.session.signInWithEmail(
            email: _email.text,
            password: _password.text,
          ));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 440),
            child: ListView(
              shrinkWrap: true,
              padding: const EdgeInsets.all(24),
              children: [
                const Icon(Icons.movie_creation_outlined, size: 44),
                const SizedBox(height: 20),
                Text(
                  'Welcome to AI Drama Studio',
                  style: Theme.of(context).textTheme.headlineSmall,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 8),
                const Text(
                  'Sign in to access your projects and synchronize your work across devices.',
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 24),
                TextField(
                  controller: _email,
                  keyboardType: TextInputType.emailAddress,
                  autofillHints: const [AutofillHints.username, AutofillHints.email],
                  decoration: const InputDecoration(
                    labelText: 'Email',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _password,
                  obscureText: true,
                  autofillHints: const [AutofillHints.password],
                  onSubmitted: (_) => _submitEmail(),
                  decoration: const InputDecoration(
                    labelText: 'Password',
                    border: OutlineInputBorder(),
                  ),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: TextStyle(
                    color: Theme.of(context).colorScheme.error,
                  )),
                ],
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: _busy ? null : _submitEmail,
                  child: Text(_busy
                      ? 'Please wait…'
                      : _creatingAccount ? 'Create account' : 'Sign in'),
                ),
                OutlinedButton.icon(
                  onPressed: _busy
                      ? null
                      : () => _run(() => widget.session.signInWithGoogle()),
                  icon: const Icon(Icons.account_circle_outlined),
                  label: const Text('Continue with Google'),
                ),
                TextButton(
                  onPressed: _busy
                      ? null
                      : () => setState(() {
                            _creatingAccount = !_creatingAccount;
                            _error = null;
                          }),
                  child: Text(_creatingAccount
                      ? 'Already have an account? Sign in'
                      : 'New here? Create an account'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _WorkspaceBootstrap extends StatefulWidget {
  const _WorkspaceBootstrap({
    required this.session,
    required this.user,
    super.key,
  });
  final FirebaseSession session;
  final User user;

  @override
  State<_WorkspaceBootstrap> createState() => _WorkspaceBootstrapState();
}

class _WorkspaceBootstrapState extends State<_WorkspaceBootstrap> {
  late final Future<Widget> _workspace = _createWorkspace();

  Future<Widget> _createWorkspace() async {
    const configuredBaseUrl = String.fromEnvironment('API_BASE_URL');
    final baseUri = Uri.tryParse(configuredBaseUrl);
    if (baseUri == null ||
        !baseUri.hasAuthority ||
        (baseUri.scheme != 'https' && baseUri.scheme != 'http')) {
      return _StatusScreen(
        title: 'API endpoint required',
        message: 'You are signed in, but API_BASE_URL is not configured. '
            'Set it to the deployed AI Drama API URL to enable project sync.',
        onSignOut: widget.session.signOut,
      );
    }

    final store = await OutboxStore.open();
    final transport = HttpSyncTransport(
      baseUri: baseUri,
      tokenProvider: widget.session,
    );
    final repository = ProjectRepository(store: store, transport: transport);
    final coordinator = SyncCoordinator(
      changeFeedRunner: ChangeFeedSyncRunner(store: store, transport: transport),
      outboxRunner: OutboxSyncRunner(store: store, transport: transport),
    );
    final conflicts = ProjectConflictRepository(store: store, transport: transport);
    return ProjectWorkspaceScreen(
      ownerId: widget.user.uid,
      repository: repository,
      outboxStore: store,
      syncCoordinator: coordinator,
      conflictRepository: conflicts,
      onSignOut: widget.session.signOut,
    );
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Widget>(
      future: _workspace,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const _StatusScreen(
            title: 'Preparing your workspace',
            message: 'Opening your account-scoped offline project store…',
            loading: true,
          );
        }
        if (snapshot.hasError || !snapshot.hasData) {
          return _StatusScreen(
            title: 'Workspace unavailable',
            message: snapshot.error?.toString() ?? 'Could not open the workspace.',
            onSignOut: widget.session.signOut,
          );
        }
        return snapshot.requireData;
      },
    );
  }
}

class _StatusScreen extends StatelessWidget {
  const _StatusScreen({
    required this.title,
    required this.message,
    this.loading = false,
    this.onSignOut,
  });
  final String title;
  final String message;
  final bool loading;
  final Future<void> Function()? onSignOut;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (loading) const CircularProgressIndicator(),
                  if (loading) const SizedBox(height: 20),
                  Text(title, style: Theme.of(context).textTheme.headlineSmall),
                  const SizedBox(height: 12),
                  SelectableText(message, textAlign: TextAlign.center),
                  if (onSignOut != null) ...[
                    const SizedBox(height: 20),
                    OutlinedButton(
                      onPressed: onSignOut,
                      child: const Text('Sign out'),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
