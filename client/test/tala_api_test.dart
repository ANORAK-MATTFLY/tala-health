import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';

import 'fixtures.dart';

void main() {
  test('uploads every file under "files" and parses the analysis', () async {
    late http.Request sent;
    final api = TalaApi('http://srv:8000', client: MockClient((req) async {
      sent = req;
      return json(analysisJson());
    }));
    final result = await api.analyze([UploadFile('a.dcm', [1]), UploadFile('b.dcm', [2])]);
    expect(sent.url.toString(), 'http://srv:8000/api/breast/analyses');
    expect(RegExp('name="files"').allMatches(String.fromCharCodes(sent.bodyBytes)).length, 2);
    expect(result.breasts.single.flagged, isTrue);
    expect(result.evaluation.totalBreasts, 2601);
  });

  test('uploads carry the login', () async {
    late http.Request sent;
    final api = TalaApi('http://srv', client: withLogin(MockClient((req) async {
      sent = req;
      return json(analysisJson());
    })));
    expect(await api.login('hgr kinshasa', 'x'), 'HGR Kinshasa');
    await api.analyze([UploadFile('a.dcm', [1])]);
    expect(sent.headers['Authorization'], 'Bearer jeton');
  });

  test('refuses more than four images without calling the server', () async {
    final api = TalaApi('http://srv', client: MockClient((_) async => fail('called')));
    await expectLater(
      api.analyze([for (var i = 0; i < 5; i++) UploadFile('$i.dcm', [1])]),
      throwsA(isA<TalaApiException>()),
    );
  });

  test('passes on the reasons the server gives for unreadable files', () async {
    final api = TalaApi('http://srv', client: MockClient((_) async => json({
          'detail': {
            'message': "Aucun fichier n'a pu être lu.",
            'files': [{'name': 'notes.txt', 'problem': 'illisible'}],
          },
        }, 422)));
    await expectLater(
      api.analyze([UploadFile('notes.txt', [1])]),
      throwsA(isA<TalaApiException>()
          .having((e) => e.message, 'message', "Aucun fichier n'a pu être lu.")
          .having((e) => e.files.single.problem, 'problem', 'illisible')),
    );
  });

  test('an unreachable server gives a clear message', () async {
    final api = TalaApi('http://srv', client: MockClient((_) async => throw http.ClientException('refused')));
    await expectLater(api.demoCases(),
        throwsA(isA<TalaApiException>().having((e) => e.message, 'message', contains('Impossible de joindre'))));
    expect(await api.problem(), isNotNull);
  });
}
