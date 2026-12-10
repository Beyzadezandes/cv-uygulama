import 'package:flutter_test/flutter_test.dart';
import 'package:kariyerizi/screens/jobs.dart';

void main() {
  test('Türkçe ilan çevrilecek sayılmaz, İngilizce sayılır', () {
    expect(looksTurkish('Python geliştirici aranıyor. Deneyim sahibi olan ve takım çalışmasına yatkın adaylar için.'), isTrue);
    expect(looksTurkish('We are looking for a backend engineer with experience in Python and AWS.'), isFalse);
  });

  test('HTML ilan metni düz metne çevrilir', () {
    expect(plainText('<p>Merhaba&nbsp;dünya</p><ul><li>Python</li></ul>'), 'Merhaba dünya\n• Python');
  });
}
