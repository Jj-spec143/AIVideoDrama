import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:ai_video_drama/main.dart';

void main() {
  testWidgets('studio starter screen remains available as an explicit override',
      (tester) async {
    await tester.pumpWidget(
      const DramaStudioApp(workspace: StudioHomePage()),
    );

    expect(find.text('DRAMA STUDIO'), findsOneWidget);
    expect(find.text('Your next story\\nstarts here.'), findsOneWidget);
    expect(find.text('Create project'), findsOneWidget);
    expect(find.text('No projects yet'), findsOneWidget);
  });
}
