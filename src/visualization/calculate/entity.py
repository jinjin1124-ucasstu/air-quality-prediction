class entity:

    def __getattr__(self, item):
        return item

    def __setattr__(self, key, value):
        super().__setattr__(key, value)
