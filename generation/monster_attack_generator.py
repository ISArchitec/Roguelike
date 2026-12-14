import random

from game import IAreaAttack


class MonsterAttackGenerator:
    def withAttackPool(self, attack_pool: list[IAreaAttack]):
        self.attack_pool = attack_pool
        return self

    def build(self) -> IAreaAttack:
        """Choose a special attack at random from the pool."""
        return random.choice(self.attack_pool)
