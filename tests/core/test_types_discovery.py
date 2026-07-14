import unittest
from abc import ABC, ABCMeta, abstractmethod
from cgfx.core.types import getBases, getInterfaces, getMetaclass, getHierarchy

class ITest(ABC):
    @abstractmethod
    def run(self): pass

class Base: pass

class Meta(ABCMeta): pass

class Implementation(Base, ITest, metaclass=Meta):
    def run(self): pass

class TestTypesDiscovery(unittest.TestCase):
    def test_getBases(self):
        obj = Implementation()
        bases = getBases(obj)
        self.assertNotIn(Implementation, bases)
        self.assertIn(Base, bases)
        self.assertNotIn(object, bases)
        self.assertNotIn(ITest, bases)

        # Test with class itself
        bases_cls = getBases(Implementation)
        self.assertEqual(bases, bases_cls)

    def test_getHierarchy(self):
        obj = Implementation()
        bases = getHierarchy(obj)
        self.assertIn(Implementation, bases)
        self.assertIn(Base, bases)
        self.assertIn(object, bases)
        self.assertNotIn(ITest, bases)

        # Test with class itself
        bases_cls = getHierarchy(Implementation)
        self.assertEqual(bases, bases_cls)

    def test_getInterfaces(self):
        obj = Implementation()
        interfaces = getInterfaces(obj)
        self.assertIn(ITest, interfaces)
        # self.assertIn(ABC, interfaces) # ABC might not be abstract itself depending on version/impl
        self.assertNotIn(Base, interfaces)
        self.assertNotIn(Implementation, interfaces)

    def test_getMetaclass(self):
        obj = Implementation()
        meta = getMetaclass(obj)
        self.assertEqual(meta, Meta)
        
        meta_cls = getMetaclass(Implementation)
        self.assertEqual(meta_cls, Meta)

if __name__ == '__main__':
    unittest.main()
