# Monte Carlo

Generates a simulated population from a small table of **archetypes**: typical respondents and their
answers. Use it to see what results a theory predicts before you collect data, for teaching, or to try
out an analysis. It replaces the incoming data with the simulated rows.

## The archetype table

The data coming into the step has **one row per archetype**: a column with the names, and one numeric
column per question.

| Name | Q1 | Q2 | Q3 |
| --- | --- | --- | --- |
| Neutral | 2 | 2 | 2 |
| Anxious | 4 | 3 | 2 |
| Outgoing | 1 | 2 | 4 |

One archetype is the **neutral** baseline. Each of the others is a **factor**: the differences between
its answers and the neutral ones are its effect.

To make the table in StatPrism, create an empty dataset, set the questions to **Integer** in
{doc}`add-rows`, and enter each archetype as a respondent. Duplicating the neutral one and changing only
the answers that differ saves typing.

Every archetype needs its own name, and the neutral one an answer to every question. An answer missing
for another archetype is taken to be the neutral one, and a note lists these. There can be up to 21
archetypes, the neutral one included.

## Settings

- **Rows to generate**: the size of the population.
- **Noise σ**: the standard deviation of the random part of every answer.
- **Random seed**: the same seed gives the same population.
- **Names** and **Neutral**: the column with the names, and the neutral archetype.
- **Correlations between archetypes**: how often two factors occur together, from −1 to 1. The numbers
  above the columns are those of the archetypes on the left. Shown when there are at least two factors.

## How answers are generated

1. Every simulated respondent is randomly *high* or *not high* on each factor, with equal chances. The
   correlations you entered set how these go together.
2. An answer is the neutral answer, plus the effects of the factors on which the respondent is high,
   plus the noise.
3. Answers are limited to the range that occurs in the archetype table, and rounded when all questions
   have whole numbers.

The card lists the correlations that were requested and those obtained. Text columns are dropped, and
the **ID** column is numbered anew.
