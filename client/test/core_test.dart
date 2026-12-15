import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:tala_health/core/settings.dart';
import 'package:tala_health/core/wording.dart';

void main() {
  test('wording rules', () {
    expect(oneIn(0.5), 2);
    expect(oneIn(1 - 0.9), 10);
    expect(roundTo5(0.87), 85);
    expect(decimal(0.783, 3), '0,783');
    expect(thousands(2601), '2 601');
    expect(prevalencePhrase(0.506), '1 sein sur 2');
    expect(prevalencePhrase(0.1), '10 seins sur 100');
    expect(gaugeLevel(0.4, 0.4), 0.5);
    expect(strength(0.45, 0.4235), contains('cas limite'));
  });

  test('server address is normalised and remembered', () async {
    expect(ServerSettings.normalise(' 192.168.1.20:8000/ '), 'http://192.168.1.20:8000');
    expect(ServerSettings.normalise('https://tala.example/x'), 'https://tala.example');
    expect(() => ServerSettings.normalise(''), throwsFormatException);
    SharedPreferences.setMockInitialValues({});
    await (await ServerSettings.load()).setUrl('10.0.0.5:8000');
    expect((await ServerSettings.load()).url, 'http://10.0.0.5:8000');
  });
}
