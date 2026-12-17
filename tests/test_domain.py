"""Unit tests for the pure ThoughtWeb DDD domain layer."""

from __future__ import annotations

import unittest

from src.domain import (
    BranchColor,
    CircularHierarchyError,
    InvalidCrossLinkError,
    Position,
    SpatialLayoutService,
    ThoughtContextBuilder,
    ThoughtTitle,
    ThoughtWeb,
)


class TestThoughtWebDomain(unittest.TestCase):
    def test_flexible_arbitrary_nesting_and_depth_scale(self) -> None:
        web = ThoughtWeb()
        root = web.add_root(ThoughtTitle("Music"), Position(0, 0), BranchColor("#7aa2f7"))
        lvl1 = web.sprout_child(root.id, ThoughtTitle("Album 1"))
        lvl2 = web.sprout_child(lvl1.id, ThoughtTitle("Track 3"))
        lvl3 = web.sprout_child(lvl2.id, ThoughtTitle("Bridge chord change"))

        self.assertEqual(web.depth_of(root.id), 0)
        self.assertEqual(web.depth_of(lvl1.id), 1)
        self.assertEqual(web.depth_of(lvl2.id), 2)
        self.assertEqual(web.depth_of(lvl3.id), 3)
        self.assertLess(
            SpatialLayoutService.node_radius(3),
            SpatialLayoutService.node_radius(1),
        )
        # Color inherits down the branch automatically
        self.assertEqual(web.effective_color(lvl3.id).hex, "#7aa2f7")

    def test_reparent_prevents_cycles(self) -> None:
        web = ThoughtWeb()
        a = web.add_root(ThoughtTitle("A"), Position(0, 0))
        b = web.sprout_child(a.id, ThoughtTitle("B"))
        c = web.sprout_child(b.id, ThoughtTitle("C"))

        with self.assertRaises(CircularHierarchyError):
            web.reparent_thought(a.id, c.id)

        with self.assertRaises(CircularHierarchyError):
            web.reparent_thought(b.id, b.id)

    def test_move_subtree_moves_all_descendants(self) -> None:
        web = ThoughtWeb()
        root = web.add_root(ThoughtTitle("Root"), Position(10, 20))
        child = web.sprout_child(root.id, ThoughtTitle("Child"), Position(100, 200))
        grand = web.sprout_child(child.id, ThoughtTitle("Grand"), Position(150, 250))

        web.move_thought(root.id, dx=50, dy=-10, move_subtree=True)
        self.assertEqual(web.get_thought(root.id).position, Position(60, 10))
        self.assertEqual(web.get_thought(child.id).position, Position(150, 190))
        self.assertEqual(web.get_thought(grand.id).position, Position(200, 240))

    def test_delete_cascades_subtree_and_cleans_cross_links(self) -> None:
        web = ThoughtWeb()
        r1 = web.add_root(ThoughtTitle("R1"), Position(0, 0))
        c1 = web.sprout_child(r1.id, ThoughtTitle("C1"))
        r2 = web.add_root(ThoughtTitle("R2"), Position(300, 0))

        self.assertTrue(web.toggle_cross_link(c1.id, r2.id))
        self.assertEqual(len(web.all_cross_links()), 1)

        removed = web.delete_thought(r1.id)
        self.assertEqual(set(removed), {r1.id, c1.id})
        self.assertEqual(len(web.all_cross_links()), 0)
        self.assertEqual(len(web.all_thoughts()), 1)

    def test_cross_link_rejects_self_link_and_toggles(self) -> None:
        web = ThoughtWeb()
        a = web.add_root(ThoughtTitle("A"), Position(0, 0))
        b = web.add_root(ThoughtTitle("B"), Position(200, 0))

        with self.assertRaises(InvalidCrossLinkError):
            web.toggle_cross_link(a.id, a.id)

        self.assertTrue(web.toggle_cross_link(a.id, b.id))
        self.assertFalse(web.toggle_cross_link(b.id, a.id))
        self.assertEqual(len(web.all_cross_links()), 0)

    def test_context_builder_assembles_ai_ready_neighborhood(self) -> None:
        web = ThoughtWeb()
        field = web.add_root(ThoughtTitle("Coding"), Position(0, 0))
        proj = web.sprout_child(field.id, ThoughtTitle("Thought Web"))
        sib = web.sprout_child(field.id, ThoughtTitle("Other Project"))
        detail = web.sprout_child(proj.id, ThoughtTitle("Zoom Curve"))
        other_root = web.add_root(ThoughtTitle("Design"), Position(400, 0))
        web.toggle_cross_link(proj.id, other_root.id)

        ctx = ThoughtContextBuilder.build(web, proj.id)
        self.assertEqual(ctx.breadcrumb_titles(), ["Coding", "Thought Web"])
        self.assertEqual([s.id for s in ctx.siblings], [sib.id])
        self.assertEqual([c.id for c in ctx.children], [detail.id])
        self.assertEqual([x.id for x in ctx.cross_linked], [other_root.id])


if __name__ == "__main__":
    unittest.main()
