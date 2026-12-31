import unittest
import manga as m


class EffectFilter(unittest.TestCase):
    def effect(self, text, cls="text_free", angle=0):
        region = m.TextRegion(0, [], text, angle=angle, det_class=cls)
        return m.MangaTranslator._is_free_sound_effect(region)

    def test_unicode_repetition_in_free_lettering(self):
        for text in ("NOOOOOO!", "ＢＲＲＲＲＲ", "轰轰轰", "咚 咚 咚", "ドキドキ",
                     "ゴゴゴゴ", "ザーーッ！", "쿠쿠쿠쿵", "쿵 쿵 쿵"):
            with self.subTest(text=text):
                self.assertTrue(self.effect(text))
                self.assertFalse(self.effect(text, "text_bubble"))

    def test_caps_dialogue_numbers_names_and_reduplication_survive(self):
        for text in ("I'M BACK!", "NO WAY!", "WE ARE HERE", "NOOOOO, WAIT!",
                     "人人", "我想了想", "大丈夫？", "コーヒー", "가자", "하하", "10000"):
            with self.subTest(text=text):
                self.assertFalse(self.effect(text))

    def test_large_illustrated_scream_can_have_a_bubble_detection(self):
        import numpy as np
        image = np.zeros((800, 900, 3), dtype=np.uint8)
        r = m.TextRegion(0, [], "AAAARGH", rect=(90, 20, 620, 370), det_class="text_bubble")
        self.assertTrue(m.MangaTranslator._is_free_sound_effect(r, image))
        r.source_text = "WAIT FOR ME!"
        self.assertFalse(m.MangaTranslator._is_free_sound_effect(r, image))

    def test_colored_texture_needs_weak_ocr_and_low_ink_contrast(self):
        import numpy as np
        image = np.full((300, 500, 3), (190, 130, 90), dtype=np.uint8)
        bad = m.TextRegion(0, [], "a++b*Mx++", rect=(0, 0, 200, 80))
        real = m.TextRegion(1, [], "YOUR LEVEL IS UP!", rect=(0, 100, 200, 80))
        math = m.TextRegion(2, [], "a++b*Mx++", rect=(0, 200, 200, 80))
        image[200:280:2] = 255
        m.MangaTranslator._protect_printed_art(image, [bad, real, math])
        self.assertTrue(bad.no_touch)
        self.assertEqual((real.kind, math.kind), ("dialogue", "dialogue"))

    def test_artwork_needs_scale_change_and_color(self):
        import numpy as np
        image = np.full((600, 700, 3), 255, dtype=np.uint8)
        image[0:100] = (220, 100, 10)
        def block(h):
            return np.array([[0,0],[130,0],[130,h],[0,h]])
        r = m.TextRegion(0, [], "FANCY TITLE ocr noise", rect=(0, 0, 500, 350),
                         det_class="text_free", ocr_polys=[block(98),block(104),block(85)])
        m.MangaTranslator._protect_printed_art(image, [r])
        self.assertEqual(r.kind, 'dialogue')
        r.ocr_polys[-1] = block(16)
        m.MangaTranslator._protect_printed_art(image, [r])
        self.assertEqual(r.kind, 'sfx')

    def test_nearby_text_must_be_on_the_rim(self):
        import numpy as np
        image = np.full((700, 800, 3), 255, dtype=np.uint8)
        def bubble(box, n):
            return m.TextRegion(0, [], "text", rect=box, det_class="text_bubble",
                                ocr_polys=[None]*n)
        parent = bubble((100, 100, 400, 200), 4)
        edge = bubble((93, 261, 38, 40), 1)
        separate = bubble((105, 350, 38, 40), 1)
        self.assertEqual(m.MangaTranslator._without_rim_fragments([parent, edge, separate]),
                         [parent, separate])

    def test_corner_requires_both_geometry_and_ink_density(self):
        import numpy as np
        def box(x,y,w,h):
            return np.array([[x,y],[x+w,y],[x+w,y+h],[x,y+h]])
        words = "WE WILL MEET AGAIN AT THE BRIDGE"
        for left, prefix in [(0, "Some"), (160, "Some"), (0, "THE")]:
            r = m.TextRegion(0, [], prefix + ' ' + words, rect=(0,0,400,200),
                             det_class="text_bubble", ocr_polys=[box(left,1,24,27),
                             box(79,9,241,39),box(8,51,385,40),box(88,100,212,37)])
            m.MangaTranslator._without_rim_fragments([r])
            self.assertEqual(r.source_text, words if not left and prefix=="Some" else prefix+' '+words)
