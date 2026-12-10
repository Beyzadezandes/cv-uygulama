// Konumdan bölge ve şehir tanıma (web'deki kurallarla aynı).
import 'package:flutter_test/flutter_test.dart';
import 'package:kariyerizi/region.dart';

void main() {
  test('Türkiye şehirleri ve yurt dışı ayrılır', () {
    final cases = <String, (bool, String?)>{
      'İstanbul, Türkiye': (true, 'İstanbul'),
      'ISTANBUL': (true, 'İstanbul'),
      'Izmir (Hybrid)': (true, 'İzmir'),
      'Remote (Turkey)': (true, null),
      'Kadıköy': (true, 'İstanbul'),
      'Gebze, Kocaeli': (true, 'Kocaeli'),
      'Van': (true, 'Van'),
      'Vancouver, Canada': (false, null),
      'Berlin': (false, null),
      'US Only': (false, null),
      'Batman Street, London': (false, null),
      '': (false, null),
    };
    cases.forEach((location, expected) {
      expect(isTurkey(location), expected.$1, reason: location);
      expect(cityOf(location), expected.$2, reason: location);
    });
  });
}
