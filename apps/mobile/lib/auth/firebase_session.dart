import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';

import '../sync/sync_transport.dart';
import 'firebase_client_options.dart';

/// Firebase Authentication session adapter for the existing API transport.
///
/// Firebase SDK owns persistence and refresh-token storage. Call
/// [getAccessToken] for each protected API request; Firebase returns a valid
/// ID token and refreshes it when required.
class FirebaseSession implements AccessTokenProvider {
  FirebaseSession._(this._auth);

  final FirebaseAuth _auth;

  static Future<FirebaseSession> initialize({
    FirebaseOptions? options,
    FirebaseAuth? auth,
  }) async {
    if (Firebase.apps.isEmpty) {
      await Firebase.initializeApp(
        options: options ?? FirebaseClientOptions.fromEnvironment(),
      );
    }
    return FirebaseSession._(auth ?? FirebaseAuth.instance);
  }

  User? get currentUser => _auth.currentUser;

  String? get ownerId => _auth.currentUser?.uid;

  Stream<User?> get userChanges => _auth.userChanges();

  Future<UserCredential> signInWithEmail({
    required String email,
    required String password,
  }) {
    return _auth.signInWithEmailAndPassword(
      email: email.trim(),
      password: password,
    );
  }

  Future<UserCredential> createEmailAccount({
    required String email,
    required String password,
  }) {
    return _auth.createUserWithEmailAndPassword(
      email: email.trim(),
      password: password,
    );
  }

  Future<UserCredential> signInWithGoogle() {
    return _auth.signInWithProvider(GoogleAuthProvider());
  }

  Future<void> signOut() => _auth.signOut();

  @override
  Future<String?> getAccessToken() async {
    final user = _auth.currentUser;
    if (user == null) return null;
    final token = await user.getIdToken();
    if (token == null || token.trim().isEmpty) return null;
    return token;
  }
}
