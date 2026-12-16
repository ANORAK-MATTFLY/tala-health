import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:tala_health/core/settings.dart';
import 'package:tala_health/features/account/session.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';
import 'package:tala_health/features/breast/domain/models.dart';
import 'package:tala_health/features/central/central.dart';
import 'package:tala_health/features/central/feedback_card.dart';
import 'package:tala_health/core/theme.dart';
import 'package:tala_health/main.dart';

import 'fixtures.dart';

Map<String, Object?> central({bool connected = true, String licence = 'valid', bool allowed = true, bool accepted = false}) => {
      'connected': connected, 'address': 'https://central.tala.cd', 'hospital': 'HGR Goma',
      'licence': connected ? {'plan': 'Standard', 'expires': '2026-12-31', 'state': licence} : null,
      'images_allowed': allowed, 'images_accepted': accepted, 'release': {'version': '1.2.0', 'notes': 'Plus rapide.'},
      'last_sync': '2026-12-16T09:00:00+01:00', 'problem': '', 'waiting': 2, 'version': '1.0.0',
    };

void main() {
  group('administrator', () {
    late List<http.Request> requests;
    late Map<String, Object?> state;

    Future<void> signIn(WidgetTester tester) async {
      tester.view.physicalSize = const Size(1200, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      SharedPreferences.setMockInitialValues({});
      requests = [];
      final settings = await ServerSettings.load();
      final client = MockClient((req) async {
        requests.add(req);
        if (req.url.path == '/api/central') return json(state);
        if (req.url.path == '/api/auth/login') return json({'token': 'jeton', 'account': {'name': 'Chef', 'role': 'administrator'}});
        return json(casesJson);
      });
      await tester.pumpWidget(TalaApp(settings: settings, session: Session(TalaApi(settings.url, client: client))));
      await tester.enterText(find.byType(TextField).at(0), 'Chef');
      await tester.enterText(find.byType(TextField).at(1), '4826');
      await tester.tap(find.text('Se connecter'));
      await tester.pumpAndSettle();
    }

    Future<void> open(WidgetTester tester) async {
      await tester.tap(find.byTooltip('Chef, Administrateur'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('TALA Central'));
      await tester.pumpAndSettle();
    }

    testWidgets('connects the hospital with the code of the TALA team', (tester) async {
      state = central(connected: false);
      await signIn(tester);
      await open(tester);
      await tester.enterText(find.widgetWithText(TextField, 'Adresse'), 'https://central.tala.cd');
      await tester.enterText(find.widgetWithText(TextField, "Code donné par l'équipe TALA"), 'ABCD-EFGH');
      state = central();
      await tester.tap(find.text('Connecter cet hôpital'));
      await tester.pumpAndSettle();
      expect(jsonDecode(requests.last.body), {'address': 'https://central.tala.cd', 'code': 'ABCD-EFGH'});
      expect(find.text('Connecté : HGR Goma'), findsOneWidget);
      expect(find.textContaining('La version 1.2.0 est disponible'), findsOneWidget);

      await tester.tap(find.byType(Switch));
      await tester.pumpAndSettle();
      expect(requests.last.method, 'PATCH');
      expect(jsonDecode(requests.last.body), {'images_accepted': true});
    });

    testWidgets('images cannot be accepted before the TALA team allows them', (tester) async {
      state = central(allowed: false);
      await signIn(tester);
      await open(tester);
      expect(tester.widget<SwitchListTile>(find.byType(SwitchListTile)).onChanged, isNull);
    });

    testWidgets('an expired licence is said, and stops nothing', (tester) async {
      state = central(licence: 'expired');
      await signIn(tester);
      expect(find.textContaining('a expiré le 31/12/2026. Vous pouvez continuer'), findsOneWidget);
      expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton, 'Importer une mammographie')).onPressed, isNotNull);
    });
  });

  group('opinion', () {
    Map<String, Opinion>? sent;
    bool? shared;

    Future<void> pumpCard(WidgetTester tester, {bool canShare = true, int images = 2}) async {
      tester.view.physicalSize = const Size(1000, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      sent = null;
      final analysis = Analysis.fromJson({...analysisJson(), 'exam': 'a' * 32});
      await tester.pumpWidget(MaterialApp(
        theme: buildTheme(Brightness.light),
        home: Scaffold(
          body: FeedbackCard(
            analysis: analysis,
            canShareImages: canShare,
            send: (opinions, {required shareImages}) async {
              sent = opinions;
              shared = shareImages;
              return shareImages ? images : 0;
            },
          ),
        ),
      ));
    }

    Future<void> tap(WidgetTester tester, Finder finder) async {
      await tester.tap(finder);
      await tester.pumpAndSettle();
    }

    testWidgets('needs an answer, and says where the conclusion comes from', (tester) async {
      await pumpCard(tester);
      await tap(tester, find.text('Envoyer mon avis'));
      expect(sent, isNull);
      await tap(tester, find.text("Pas d'accord"));
      await tap(tester, find.byType(DropdownMenu<Conclusion>));
      await tap(tester, find.text('Pas de cancer').last);
      await tap(tester, find.text('Envoyer mon avis'));
      expect(find.text("Indiquez d'où vient la conclusion."), findsOneWidget);
      await tap(tester, find.byType(DropdownMenu<Basis>));
      await tap(tester, find.text('Biopsie').last);
      await tap(tester, find.text('Envoyer mon avis'));
      expect(sent!['R']!.toJson(), {'agrees': false, 'conclusion': 'no_cancer', 'basis': 'biopsy'});
      expect(shared, isFalse); // never without the doctor's choice
      expect(find.textContaining('Merci'), findsOneWidget);
    });

    testWidgets('shared images come with a reference, to withdraw them', (tester) async {
      await pumpCard(tester);
      await tap(tester, find.text("D'accord"));
      await tap(tester, find.byType(Checkbox));
      await tap(tester, find.text('Envoyer mon avis'));
      expect(shared, isTrue);
      expect(sent!['R']!.toJson(), {'agrees': true, 'conclusion': 'unknown', 'basis': 'none'});
      expect(find.textContaining('a' * 32), findsOneWidget);
    });

    testWidgets('images are not offered without both agreements', (tester) async {
      await pumpCard(tester, canShare: false);
      expect(find.byType(Checkbox), findsNothing);
    });
  });

  test('sends the opinion with the files the doctor shares', () async {
    late http.Request request;
    final api = TalaApi('http://srv', client: MockClient((req) async {
      request = req;
      return json({'images': 1});
    }));
    const opinion = Opinion(agrees: true, conclusion: Conclusion.cancer, basis: Basis.biopsy);
    expect(await api.sendFeedback('abc', {'L': opinion}, files: [UploadFile('a.dcm', [1])], labels: {0: ViewLabel.leftCc}), 1);
    final body = utf8.decode(request.bodyBytes, allowMalformed: true);
    expect(request.url.path, '/api/breast/feedback');
    for (final part in ['name="files"', 'name="labels"', 'name="exam"', '{"L":{"agrees":true,"conclusion":"cancer","basis":"biopsy"}}']) {
      expect(body, contains(part));
    }
  });
}
