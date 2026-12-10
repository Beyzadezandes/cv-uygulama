// Geri gezinmesi: Geri / ← bir önceki bölüme döner. Sunucu sahte istemciyle taklit edilir.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:kariyerizi/api.dart';
import 'package:kariyerizi/models.dart';
import 'package:kariyerizi/screens/home.dart';

void main() {
  testWidgets('← ve Geri tuşu bir önceki bölüme döner', (tester) async {
    final api = Api(
      store: MemoryKeyStore(),
      client: MockClient((request) async {
        final path = request.url.path;
        final body = path == '/notifications' ? '{"unread":0,"items":[]}' : (path == '/base-cv' ? '{}' : '[]');
        return http.Response(body, 200, headers: {'content-type': 'application/json; charset=utf-8'});
      }),
    );
    await api.load();
    await api.markNoticeSeen('u1');
    final key = GlobalKey<HomeScreenState>();
    await tester.pumpWidget(MaterialApp(home: HomeScreen(key: key, api: api, user: User(id: 'u1', email: 'mobil-test@example.test', displayName: 'Deneme', role: 'user'), onSignOut: () {}, onReplayIntro: () {})));
    await tester.pump(const Duration(milliseconds: 500));

    expect(find.byTooltip('Geri: Genel Bakış'), findsNothing); // ilk ekranda geri düğmesi yok
    key.currentState!.goTo(1);
    await tester.pump(const Duration(milliseconds: 500));
    key.currentState!.goTo(2);
    await tester.pump(const Duration(milliseconds: 500));

    await tester.tap(find.byTooltip('Geri: İlanlar'));
    await tester.pump(const Duration(milliseconds: 500));
    expect(tester.widget<NavigationBar>(find.byType(NavigationBar)).selectedIndex, 1);

    // Android Geri tuşu
    await tester.binding.handlePopRoute();
    await tester.pump(const Duration(milliseconds: 500));
    expect(tester.widget<NavigationBar>(find.byType(NavigationBar)).selectedIndex, 0);
    expect(find.byTooltip('Geri: Genel Bakış'), findsNothing);
  });

  testWidgets('ilk girişte ilan bilgilendirmesi bir kez çıkar', (tester) async {
    final api = Api(
      store: MemoryKeyStore(),
      client: MockClient((request) async {
        final path = request.url.path;
        final body = path == '/notifications' ? '{"unread":0,"items":[]}' : (path == '/base-cv' ? '{}' : '[]');
        return http.Response(body, 200, headers: {'content-type': 'application/json; charset=utf-8'});
      }),
    );
    await api.load();
    final user = User(id: 'u2', email: 'mobil-test@example.test', displayName: 'Deneme', role: 'user');
    await tester.pumpWidget(MaterialApp(home: HomeScreen(api: api, user: user, onSignOut: () {}, onReplayIntro: () {})));
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text('İlanlar nasıl saklanır?'), findsOneWidget);
    expect(find.textContaining('kaydetmeyi unutmayın'), findsOneWidget);
    await tester.tap(find.text('Anladım'));
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text('Anladım'), findsNothing);
    expect(await api.noticeSeen('u2'), isTrue);
  });
}
