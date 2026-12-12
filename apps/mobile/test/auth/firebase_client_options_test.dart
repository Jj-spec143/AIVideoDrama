import 'package:flutter_test/flutter_test.dart';

import 'package:ai_video_drama/auth/firebase_client_options.dart';

void main() {
  test('Firebase client configuration fails closed when values are absent', () {
    expect(
      FirebaseClientOptions.fromEnvironment,
      throwsA(
        isA<StateError>().having(
          (error) => error.message,
          'message',
          allOf(
            contains('FIREBASE_API_KEY'),
            contains('FIREBASE_APP_ID'),
            contains('FIREBASE_MESSAGING_SENDER_ID'),
            contains('FIREBASE_PROJECT_ID'),
          ),
        ),
      ),
    );
  });
}
