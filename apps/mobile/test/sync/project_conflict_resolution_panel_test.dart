import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:ai_video_drama/sync/project_conflict_resolution_panel.dart';

void main() {
  testWidgets('offers explicit local and server resolution actions',
      (tester) async {
    final decisions = <bool>[];
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ProjectConflictResolutionPanel(
            onResolve: ({required keepLocalChanges}) async {
              decisions.add(keepLocalChanges);
            },
          ),
        ),
      ),
    );

    await tester.tap(find.text('Keep my local changes'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Use server version'));
    await tester.pumpAndSettle();

    expect(decisions, [true, false]);
  });

  testWidgets('shows a recoverable error when resolution fails',
      (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ProjectConflictResolutionPanel(
            onResolve: ({required keepLocalChanges}) async {
              throw StateError('session expired');
            },
          ),
        ),
      ),
    );

    await tester.tap(find.text('Keep my local changes'));
    await tester.pumpAndSettle();

    expect(find.textContaining('Could not resolve conflict:'), findsOneWidget);
    expect(find.textContaining('session expired'), findsOneWidget);
    expect(tester.widget<FilledButton>(
      find.widgetWithText(FilledButton, 'Keep my local changes'),
    ).onPressed, isNotNull);
  });

  testWidgets('disables both decisions while resolution is in progress',
      (tester) async {
    var finish = false;
    final started = Completer<void>();
    final complete = Completer<void>();
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ProjectConflictResolutionPanel(
            onResolve: ({required keepLocalChanges}) async {
              started.complete();
              await complete.future;
              finish = true;
            },
          ),
        ),
      ),
    );

    await tester.tap(find.text('Keep my local changes'));
    await tester.pump();
    await started.future;
    expect(tester.widget<FilledButton>(
      find.widgetWithText(FilledButton, 'Keep my local changes'),
    ).onPressed, isNull);
    expect(tester.widget<OutlinedButton>(
      find.widgetWithText(OutlinedButton, 'Use server version'),
    ).onPressed, isNull);

    complete.complete();
    await tester.pumpAndSettle();
    expect(finish, isTrue);
  });
}
