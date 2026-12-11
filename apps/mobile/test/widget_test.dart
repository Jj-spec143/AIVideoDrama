import 'package:flutter_test/flutter_test.dart';
import 'package:ai_video_drama/main.dart';

void main() {
  testWidgets('studio home screen renders the project starter', (tester) async {
    await tester.pumpWidget(const DramaStudioApp());

    expect(find.text('DRAMA STUDIO'), findsOneWidget);
    expect(find.text('Your next story\nstarts here.'), findsOneWidget);
    expect(find.text('Create project'), findsOneWidget);
    expect(find.text('No projects yet'), findsOneWidget);
  });
}
