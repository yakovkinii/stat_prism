# Group Values

Bins a numeric column into ordered groups using the borders you provide.

- **Borders between groups**: `30, 50` gives three groups.
- **A border value goes to** decides where a value exactly on a border belongs. With the borders
  `30, 50`:
  - *Higher group* (default): **under 30**, **30 to under 50**, **50 or more**;
  - *Lower group*: **30 or less**, **over 30 to 50**, **over 50**.
- You can name the groups yourself or let StatPrism name them automatically, as above. The card
  lists the resulting groups.

The grouped column is added as a new **ordinal** column, leaving the original untouched.
