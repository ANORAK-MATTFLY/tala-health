import 'package:flutter/services.dart';

/// What each version brought, in French, for the people who use it. Inside the app, so that they can be read without internet:
/// `assets/release_notes/<version>.md`, one for each version since the first.
class ReleaseNotes {
  const ReleaseNotes(this.version, this.text);

  final String version;
  final String text;

  static const _folder = 'assets/release_notes/';

  /// All of them, the newest first.
  static Future<List<ReleaseNotes>> load([AssetBundle? bundle]) async {
    final assets = bundle ?? rootBundle;
    final files = (await AssetManifest.loadFromAssetBundle(assets)).listAssets().where((f) => f.startsWith(_folder) && f.endsWith('.md'));
    final notes = [
      for (final file in files)
        ReleaseNotes(file.substring(_folder.length, file.length - 3), await assets.loadString(file)),
    ];
    return notes..sort((a, b) => compareVersions(b.version, a.version));
  }
}

/// The version of this app, given by the build (.github/workflows/installers.yml). Empty in development.
const installedVersion = String.fromEnvironment('TALA_VERSION');

/// As numbers: 1.10.0 comes after 1.9.0.
int compareVersions(String a, String b) {
  final left = a.split('.').map(int.parse).toList(), right = b.split('.').map(int.parse).toList();
  for (var i = 0; i < 3; i++) {
    if (left[i] != right[i]) return left[i].compareTo(right[i]);
  }
  return 0;
}

enum LineKind { title, date, heading, bullet, step, text }

/// A line of the notes. They only use a small part of Markdown, which the test of the files checks: titles, a date in
/// italics, lists, **bold** and `file names`.
class NoteLine {
  const NoteLine(this.kind, this.spans, [this.number = '']);

  final LineKind kind;

  /// Pieces of the text, in order, and whether each is bold.
  final List<(String text, bool bold)> spans;

  /// Of a step.
  final String number;

  static List<NoteLine> parse(String text) => [
        for (final line in text.split('\n').map((l) => l.trim()))
          if (line.isNotEmpty) _line(line),
      ];

  static NoteLine _line(String line) {
    if (line.startsWith('## ')) return NoteLine(LineKind.heading, _spans(line.substring(3)));
    if (line.startsWith('# ')) return NoteLine(LineKind.title, _spans(line.substring(2)));
    if (line.startsWith('- ')) return NoteLine(LineKind.bullet, _spans(line.substring(2)));
    if (RegExp(r'^\*[^*]+\*$').hasMatch(line)) return NoteLine(LineKind.date, _spans(line.substring(1, line.length - 1)));
    final step = RegExp(r'^(\d+)\. (.*)$').firstMatch(line);
    if (step != null) return NoteLine(LineKind.step, _spans(step[2]!), step[1]!);
    return NoteLine(LineKind.text, _spans(line));
  }

  static List<(String, bool)> _spans(String text) {
    final parts = text.replaceAll('`', '').split('**');
    return [
      for (final (i, part) in parts.indexed)
        if (part.isNotEmpty) (part, i.isOdd),
    ];
  }
}
