import unittest
from layout import Region as R,inspect,choose
base=[R('boot_a',10,19),R('boot_b',20,29),R('super',30,99),R('userdata',100,999)]
lab=R('ioslab',1000,3024)
def run(*extra):
    return inspect(base+list(extra),10,4000,1000)
class Layout(unittest.TestCase):
    def test_exact_capacity(self): self.assertEqual(run(lab),'model only')
    def test_missing(self): self.assertEqual(run(),'no dedicated volume')
    def test_overlap(self): self.assertEqual(run(R('ioslab',999,3100)),'overlap')
    def test_short(self): self.assertEqual(run(R('ioslab',1000,3023)),'insufficient space')
    def test_duplicate(self): self.assertEqual(run(lab,R('IOSLAB',3100,3300)),'duplicate')
    def test_reversed(self): self.assertEqual(run(R('ioslab',3000,1200)),'invalid range')
    def test_end(self): self.assertEqual(run(R('ioslab',1000,4001)),'invalid range')
    def test_partial(self): self.assertEqual(inspect([lab],10,4000,1000),'incomplete')
    def test_label(self): self.assertEqual(run(R('ioslab\0',1000,3100)),'invalid label')
    def test_timeout(self): self.assertEqual(choose(None,run(lab)),'HyperOS')
    def test_failure(self): self.assertEqual(choose('ios',run(lab),True),'HyperOS')
    def test_unsafe(self): self.assertEqual(choose('ios',run()),'HyperOS')
    def test_trial(self): self.assertEqual(choose('ios',run(lab)),'simulated iOS trial')
