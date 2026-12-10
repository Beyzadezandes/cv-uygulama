import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kariyerizi/widgets/ui.dart';

void main() {
  testWidgets('Onaylandı penceresi mesajı gösterir ve Tamam ile kapanır', (tester) async {
    await tester.pumpWidget(MaterialApp(
      home: Builder(
        builder: (context) => TextButton(
          onPressed: () => showConfirmedDialog(context, message: 'CV kaydedildi.', facts: const [('Deneyim', '2')]),
          child: const Text('aç'),
        ),
      ),
    ));
    await tester.tap(find.text('aç'));
    await tester.pumpAndSettle();
    expect(find.text('Onaylandı'), findsOneWidget);
    expect(find.text('CV kaydedildi.'), findsOneWidget);
    expect(find.text('Deneyim'), findsOneWidget);
    await tester.tap(find.text('Tamam'));
    await tester.pumpAndSettle();
    expect(find.text('Onaylandı'), findsNothing);
  });
}
