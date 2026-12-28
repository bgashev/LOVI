"""numpy не нужен, чтобы показать окно: он читается при первом обращении к np, а не при запуске."""


class _Later:
    def __getattr__(self, name):
        import numpy
        value = getattr(numpy, name)
        setattr(self, name, value)   # дальше берётся сразу, без этого метода
        return value


np = _Later()
