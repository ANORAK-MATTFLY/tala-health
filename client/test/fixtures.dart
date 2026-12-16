import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

/// A 1x1 PNG.
const png =
    'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==';

/// Same shape as backend/src/tala/api/schemas.py (AnalysisOut).
Map<String, dynamic> analysisJson({double score = 0.783, bool flagged = true, double rate = 0.87, String? truth, int views = 2, String side = 'R', String? outcome, List<String> shown = const ['R CC', 'R MLO']}) => {
      'results': [
        for (final view in shown)
        {
          'name': '$view.dcm', 'view': view, 'side': view[0], 'kind': 'dicom', 'warnings': <String>[],
          'cancer': score, 'mass': 0.2, 'calcification': 0.1, 'cancer_rate_in_study': rate,
          'image': png, 'overlay': png,
        },
      ],
      'breasts': [
        {
          'side': side, 'views': views, 'score': score, 'flagged': flagged, 'names': ['vue_1.dcm'],
          'outcome': outcome ?? (flagged ? 'suspicious' : 'no_sign'), 'cancer_rate_in_study': rate,
        },
      ],
      'problems': <Map<String, String>>[],
      'evaluation': {
        'threshold': 0.4235, 'sensitivity': 0.4992, 'specificity': 0.9, 'flagged_benign': 0.1187,
        'auc_malignant_vs_normal': 0.7559, 'auc_malignant_vs_benign': 0.7368, 'dataset': 'CMMD',
        'n': {'Malignant': 1316, 'Benign': 556, 'Normal': 729}, 'study_prevalence': 0.506, 'views_disagree': 0.2485,
      },
      'model': 'fake',
      'case': truth == null
          ? null
          : {
              'id': 'A', 'title': 'Cas A', 'subtitle': 'Sein droit', 'source': 'CMMD', 'selection': '',
              'truth': {'label': truth, 'side': 'R', 'age': 39, 'abnormality': 'mass'},
            },
    };

http.Response json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status, headers: {'content-type': 'application/json'});

const casesJson = [
  {'id': 'A', 'title': 'Cas A', 'subtitle': 'Sein droit · 39 ans', 'source': 'CMMD', 'selection': ''},
];

const loginJson = {
  'token': 'jeton',
  'account': {'name': 'Dr Mbuyi', 'role': 'doctor'},
};

/// Accepts any login, then leaves the rest to [server].
MockClient withLogin(http.Client server) => MockClient((req) async {
      if (req.url.path == '/api/auth/login') return json(loginJson);
      if (req.url.path == '/api/auth/logout') return http.Response('', 204);
      final copy = http.Request(req.method, req.url) // a request can only be sent once
        ..headers.addAll(req.headers)
        ..bodyBytes = req.bodyBytes;
      return http.Response.fromStream(await server.send(copy));
    });

MockClient fakeServer(Map<String, dynamic> analysis) => MockClient((req) async =>
    req.url.path.endsWith('/analyses') ? json(analysis) : json(casesJson));
