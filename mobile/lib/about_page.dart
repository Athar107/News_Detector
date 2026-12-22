// ignore_for_file: deprecated_member_use
import 'package:flutter/material.dart';

import 'classifier.dart';
import 'factcheck_view.dart';
import 'intro_page.dart';
import 'result_view.dart';
import 'services.dart';

class AboutPage extends StatelessWidget {
  const AboutPage({super.key, required this.model});

  final FakeNewsClassifier model;

  @override
  Widget build(BuildContext context) {
    final pal = Palette.of(context);
    final services = AppServices.maybeOf(context);
    Widget section(IconData icon, String title, String body) => SectionCard(
          title: title,
          icon: icon,
          child: Text(body, style: TextStyle(height: 1.5, color: Theme.of(context).colorScheme.onSurface)),
        );
    return Scaffold(
      appBar: AppBar(title: const Text('About', style: TextStyle(fontWeight: FontWeight.w700))),
      body: ListView(padding: const EdgeInsets.fromLTRB(16, 0, 16, 32), children: [
        section(
          Icons.auto_awesome_outlined,
          'How it works',
          'The article is cleaned and turned into word and two-word-phrase features. A machine-learning '
              'model trained on thousands of labelled news articles decides whether the writing is closer to '
              'real reporting or to fake news, and how confident it is. Highlighted words show what drove '
              'the decision.',
        ),
        section(
          Icons.thumb_up_alt_outlined,
          'Reliability check',
          'Every result says how far it can be trusted. Text that is not English (for example Urdu or '
              'Roman Urdu) gets no verdict instead of a guess. Short texts, unfamiliar topics, unsure '
              'results and opinion-style posts are marked "use with caution".',
        ),
        section(
          Icons.science_outlined,
          'Sentence breakdown',
          'Shows how much each sentence pushes the result toward FAKE or REAL. Untick sentences to see '
              'what the verdict would be without them.',
        ),
        section(
          Icons.checklist_rounded,
          'Check many',
          'Paste a list of headlines, one per line, to check them all at once. Tap any result to see '
              'its full analysis.',
        ),
        section(
          Icons.fact_check_outlined,
          'Writing checks',
          'Six simple rules look for sensational phrases, ALL-CAPS words, exclamation marks, named '
              'sources, speaking directly to the reader, and article length. They are shown alongside the '
              'verdict to help you read critically.',
        ),
        section(
          Icons.manage_search_rounded,
          'Fact-check search',
          'Finds what professional fact-checkers (such as AFP, PolitiFact or Reuters Fact Check) published '
              'about a headline, using Google\u2019s Fact Check Tools API. It needs a free Google API key, '
              'added below.',
        ),
        section(
          Icons.ios_share_rounded,
          'Share from other apps',
          'In WhatsApp, a browser or any app, tap Share on a message or link and choose Fake News Detector. '
              'It opens and checks it straight away. (Android)',
        ),
        section(
          Icons.lock_outline_rounded,
          'Privacy',
          'All analysis happens on your phone. Your text is never uploaded. When you check a link, only '
              'that page is downloaded. Fact-check search sends only the headline to Google, and only when '
              'you tap Search. History is stored on this phone and you can delete it at any time.',
        ),
        section(
          Icons.warning_amber_rounded,
          'Limitations',
          'The model learned from US politics and world news from 2015\u20132017. It judges writing style, not '
              'facts, so it can be wrong, especially on other topics, recent events, satire, opinion pieces '
              'or other languages. ${model.disclaimer}',
        ),
        if (services != null)
          SectionCard(
            title: 'Settings',
            icon: Icons.settings_outlined,
            child: Material(
              type: MaterialType.transparency,
              child: Column(children: [
                ListenableBuilder(
                  listenable: services.settings,
                  builder: (context, _) => ListTile(
                    key: const Key('settings_factcheck'),
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.key_rounded),
                    title: const Text('Fact-check API key'),
                    subtitle: Text(services.settings.factCheckKey.isEmpty ? 'Not set' : 'Saved'),
                    trailing: const Icon(Icons.chevron_right_rounded),
                    onTap: () => showFactCheckKeyDialog(context, services.settings),
                  ),
                ),
                ListTile(
                  key: const Key('settings_intro'),
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.slideshow_rounded),
                  title: const Text('Show the intro again'),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: () => Navigator.of(context).push(MaterialPageRoute(
                    builder: (c) => IntroPage(onDone: () => Navigator.of(c).pop()),
                  )),
                ),
              ]),
            ),
          ),
        const SizedBox(height: 20),
        Center(child: Text('Fake News Detector \u00b7 version 1.3', style: TextStyle(color: pal.muted, fontSize: 12))),
      ]),
    );
  }
}
