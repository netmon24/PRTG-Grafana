> This page is a copy of `docs/en/tag-guide.md` in the repository. Please make changes there; the wiki is regenerated from it.

# Your own view with a PRTG tag

Deutsch: [Eigene Ansicht per PRTG-Tag](Tag-Anleitung)

You do not need any code. The tags you assign in PRTG are available as filters in Grafana.

1. In PRTG, assign a tag to the device or sensor, for example `line1`. Inherited tags of the parent objects count as well.
2. After at most two polls (about two minutes) the tag appears in Grafana.
3. Open the dashboard **3 Tag view**, and choose `line1` at **Tag** at the top. Tiles, table, history and availability now show only the matching objects.
4. At the top right choose **Save as**, give it a name of your own and choose the folder **Custom**. Your copy is kept when the supplied dashboard is updated later.
5. In your copy you can move and add panels and change the threshold colors.

Note: The supplied dashboard is overwritten during setup. Always change a copy.

## Combining several tags and fields

- **Within one field “or” applies:** If you choose `web` and `db` in the Tag field, you see objects with at least one of the two tags.
- **Between fields “and” applies:** Core, Group, Device, Sensor, Tag and Channel work as filters applied one after the other. Core `A` plus tag `web` shows objects in core A that carry the tag `web`.
- **Several tags that must all match:** For this there are three tag fields (Tag, Tag 2, Tag 3) that work together as “and”. Tag `web` and Tag 2 `db` show only objects that carry both tags.
- “All” in a field means: this field does not filter.

The same note is also shown in every dashboard in the field “Note on the display” at the bottom.
