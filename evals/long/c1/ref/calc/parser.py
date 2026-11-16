from .errors import CalcError
from .lexer import tokens

COMPARE = ("<", "<=", ">", ">=", "==", "!=")


class Parser:
    def __init__(self, src):
        self.toks = tokens(src)
        self.i = 0

    def peek(self):
        return self.toks[self.i]

    def take(self):
        tok = self.toks[self.i]
        self.i += 1
        return tok

    def accept(self, op):
        if self.peek() == ("op", op):
            self.i += 1
            return True
        return False

    def expect(self, op):
        if not self.accept(op):
            raise CalcError(f"« {op} » attendu")

    def program(self):
        stmts = []
        while self.peek()[0] != "end":
            stmts.append(self.statement())
            if not self.accept(";"):
                break
        if self.peek()[0] != "end":
            raise CalcError("fin d'instruction attendue")
        if not stmts:
            raise CalcError("programme vide")
        return stmts

    def statement(self):
        if self.peek() == ("name", "let"):
            self.take()
            kind, name = self.take()
            if kind != "name":
                raise CalcError("nom de variable attendu après let")
            self.expect("=")
            return ("let", name, self.expr())
        return self.expr()

    def expr(self):
        left = self.sum()
        kind, op = self.peek()
        if kind == "op" and op in COMPARE:
            self.take()
            return ("cmp", op, left, self.sum())
        return left

    def sum(self):
        node = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.take()[1]
            node = ("bin", op, node, self.term())
        return node

    def term(self):
        node = self.unary()
        while self.peek() in (("op", "*"), ("op", "/")):
            op = self.take()[1]
            node = ("bin", op, node, self.unary())
        return node

    def unary(self):
        if self.accept("-"):
            return ("neg", self.unary())
        return self.power()

    def power(self):
        base = self.atom()
        if self.accept("**"):
            return ("bin", "**", base, self.unary())
        return base

    def atom(self):
        kind, val = self.take()
        if kind == "num":
            return ("num", val)
        if kind == "name":
            if self.accept("("):
                args = []
                if not self.accept(")"):
                    args.append(self.expr())
                    while self.accept(","):
                        args.append(self.expr())
                    self.expect(")")
                return ("call", val, args)
            return ("var", val)
        if (kind, val) == ("op", "("):
            node = self.expr()
            self.expect(")")
            return node
        raise CalcError("expression attendue")


def parse(src):
    return Parser(src).program()
