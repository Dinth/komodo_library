/* LanguageTool, a natural language style checker
 * Copyright (C) 2026 LanguageTool contributors
 *
 * This library is free software; you can redistribute it and/or
 * modify it under the terms of the GNU Lesser General Public
 * License as published by the Free Software Foundation; either
 * version 2.1 of the License, or (at your option) any later version.
 *
 * This library is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
 * Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public
 * License along with this library; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301
 * USA
 */
package org.languagetool.rules.pl;

import org.languagetool.Language;
import org.languagetool.languagemodel.LanguageModel;
import org.languagetool.rules.Example;
import org.languagetool.rules.ngrams.ConfusionProbabilityRule;

import java.util.ResourceBundle;
import java.util.regex.Pattern;

/**
 * Finds words that were probably confused with a similar valid word
 * ("nad może" for "nad morze", "Wiem, ze" for "Wiem, że"), using ngram
 * occurrence counts. The word pairs are in {@code confusion_sets.txt}.
 * Only active when ngram data for Polish is available.
 * @since 6.9
 */
public class PolishConfusionProbabilityRule extends ConfusionProbabilityRule {

  private static final Pattern WORD = Pattern.compile("[\\p{L}\\p{N}_]+");

  public PolishConfusionProbabilityRule(ResourceBundle messages, LanguageModel languageModel, Language language) {
    super(messages, languageModel, language);
    addExamplePair(Example.wrong("Latem pojechaliśmy nad <marker>może</marker>."),
                   Example.fixed("Latem pojechaliśmy nad <marker>morze</marker>."));
  }

  /**
   * The default only accepts ASCII letters, so a match on the first word of a
   * sentence would depend on whether the next word has a diacritic ("się", "że").
   */
  @Override
  protected boolean isCommonWord(String token) {
    return WORD.matcher(token).matches();
  }

}
