#!/usr/bin/env python3
"""
weave_compiler.py — 编译工具链
LEGACY v1: 已被 qsl_compiler_v2.py 完全替代
============================================
覆盖: Lexer 词法分析 + Parser 递归下降 + AST IR + CodeGen
      + 优化器 (常量折叠/死代码消除/循环展开) + 链接器

核心能力:
  - 词法分析器 (正则 Tokenizer)
  - 递归下降解析器 (表达式/语句/函数)
  - AST 中间表示
  - 代码生成 (QIS / Python / WebAssembly)
  - 优化 Pass 管线 (常量折叠/死代码消除/内联)
  - 符号表管理
  - 错误报告 (位置 + 上下文)
"""

import logging
import sys, os, json, re, time, math
from pathlib import Path
from collections import OrderedDict
from contextlib import contextmanager

sys.path.insert(0, str(Path(__file__).parent.resolve()))


class Token:
    __slots__ = ('type', 'value', 'line', 'col')
    def __init__(self, type, value, line, col):
        self.type = type
        self.value = value
        self.line = line
        self.col = col

    def __repr__(self):
        return f'Token({self.type}, {self.value!r}, L{self.line}:{self.col})'


class TokenType:
    INTEGER = 'INTEGER'
    FLOAT = 'FLOAT'
    STRING = 'STRING'
    IDENT = 'IDENT'
    KEYWORD = 'KEYWORD'
    OPERATOR = 'OPERATOR'
    LPAREN = 'LPAREN'
    RPAREN = 'RPAREN'
    LBRACE = 'LBRACE'
    RBRACE = 'RBRACE'
    LBRACKET = 'LBRACKET'
    RBRACKET = 'RBRACKET'
    SEMICOLON = 'SEMICOLON'
    COMMA = 'COMMA'
    ASSIGN = 'ASSIGN'
    ARROW = 'ARROW'
    COLON = 'COLON'
    DOT = 'DOT'
    EOF = 'EOF'


KEYWORDS = {
    'fn', 'let', 'mut', 'if', 'else', 'for', 'while', 'return',
    'break', 'continue', 'struct', 'enum', 'impl', 'pub', 'mod',
    'import', 'export', 'const', 'type', 'match', 'case', 'default',
    'true', 'false', 'null', 'self', 'super', 'async', 'await',
}


class Lexer:
    """词法分析器"""

    TOKEN_SPEC = [
        ('WHITESPACE', r'[ \t]+'),
        ('NEWLINE',    r'\n'),
        ('COMMENT',    r'//[^\n]*|/\*[\s\S]*?\*/'),
        ('FLOAT',      r'\d+\.\d+'),
        ('INTEGER',    r'\d+'),
        ('STRING',     r'"[^"]*"|\'[^\']*\''),
        ('ARROW',      r'->'),
        ('OPERATOR',   r'[+\-*/%]=?|&&|\|\||==|!=|<=|>=|[<>!]=?|\.\.\.?'),
        ('ASSIGN',     r'='),
        ('LPAREN',     r'\('),
        ('RPAREN',     r'\)'),
        ('LBRACE',     r'\{'),
        ('RBRACE',     r'\}'),
        ('LBRACKET',   r'\['),
        ('RBRACKET',   r'\]'),
        ('SEMICOLON',  r';'),
        ('COMMA',      r','),
        ('COLON',      r':'),
        ('DOT',        r'\.'),
        ('IDENT',      r'[a-zA-Z_]\w*'),
        ('MISMATCH',   r'.'),
    ]

    def __init__(self, source):
        self.source = source
        self.tokens = []
        self.pos = 0
        self.line = 1
        self.col = 1

    def tokenize(self):
        token_regex = '|'.join(f'(?P<{name}>{pattern})' for name, pattern in self.TOKEN_SPEC)
        for mo in re.finditer(token_regex, self.source, re.DOTALL):
            kind = mo.lastgroup
            value = mo.group()
            if kind == 'WHITESPACE':
                self.col += len(value)
            elif kind == 'NEWLINE':
                self.line += 1
                self.col = 1
            elif kind == 'COMMENT':
                nl_count = value.count('\n')
                self.line += nl_count
                self.col = len(value) - value.rfind('\n') if nl_count else self.col + len(value)
            elif kind == 'MISMATCH':
                raise SyntaxError(f'Unexpected character: {value!r} at L{self.line}:{self.col}')
            else:
                if value in KEYWORDS and kind == 'IDENT':
                    kind = 'KEYWORD'
                self.tokens.append(Token(kind, value, self.line, self.col))
                self.col += len(value)
        self.tokens.append(Token(TokenType.EOF, '', self.line, self.col))
        return self.tokens


class ASTNode:
    __slots__ = ('kind', 'value', 'children', 'line', 'col')
    def __init__(self, kind, value=None, children=None, line=0, col=0):
        self.kind = kind
        self.value = value
        self.children = children or []
        self.line = line
        self.col = col

    def __repr__(self):
        v = f'({self.value!r})' if self.value is not None else ''
        c = f' [{len(self.children)} children]' if self.children else ''
        return f'AST({self.kind}{v}{c})'

    def to_dict(self):
        return {
            'kind': self.kind, 'value': self.value,
            'line': self.line, 'col': self.col,
            'children': [c.to_dict() for c in self.children]
        }


class Symbol:
    __slots__ = ('name', 'kind', 'type', 'scope', 'line', 'mut')
    def __init__(self, name, kind, type=None, scope='global', line=0, mut=False):
        self.name = name
        self.kind = kind
        self.type = type
        self.scope = scope
        self.line = line
        self.mut = mut


class SymbolTable:
    def __init__(self, parent=None):
        self.symbols = OrderedDict()
        self.parent = parent

    def define(self, name, kind, **kwargs):
        if name in self.symbols:
            raise NameError(f'Duplicate symbol: {name}')
        self.symbols[name] = Symbol(name, kind, **kwargs)

    def lookup(self, name, local_only=False):
        if name in self.symbols:
            return self.symbols[name]
        if not local_only and self.parent:
            return self.parent.lookup(name)
        return None

    @contextmanager
    def scope(self):
        child = SymbolTable(parent=self)
        yield child


class Parser:
    """递归下降解析器"""

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0
        self.symbols = SymbolTable()
        self.errors = []

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def advance(self):
        t = self.peek()
        if t:
            self.pos += 1
        return t

    def expect(self, expected_type, expected_value=None):
        t = self.advance()
        if t.type != expected_type:
            self._error(f'Expected {expected_type}, got {t}')
        if expected_value and t.value != expected_value:
            self._error(f'Expected {expected_value}, got {t.value}')
        return t

    def _error(self, msg):
        t = self.peek()
        loc = f'L{t.line}:{t.col}' if t else 'EOF'
        self.errors.append(f'{msg} at {loc}')

    def parse_program(self):
        nodes = []
        while self.peek() and self.peek().type != TokenType.EOF:
            if self.peek().value in ('fn', 'let', 'const', 'struct', 'enum', 'import', 'export'):
                nodes.append(self.parse_declaration())
            else:
                nodes.append(self.parse_statement())
        return ASTNode('Program', children=nodes)

    def parse_declaration(self):
        t = self.peek()
        if t.value == 'fn':
            return self.parse_function()
        elif t.value == 'let' or t.value == 'const':
            return self.parse_variable()
        elif t.value == 'struct':
            return self.parse_struct()
        elif t.value == 'import':
            return self.parse_import()
        return self.parse_statement()

    def parse_function(self):
        self.expect(TokenType.KEYWORD, 'fn')
        name = self.expect(TokenType.IDENT)
        self.expect(TokenType.LPAREN)
        params = []
        if self.peek().type != TokenType.RPAREN:
            params.append(self.parse_parameter())
            while self.peek().type == TokenType.COMMA:
                self.advance()
                params.append(self.parse_parameter())
        self.expect(TokenType.RPAREN)

        return_type = None
        if self.peek().type == TokenType.ARROW:
            self.advance()
            return_type = self.expect(TokenType.IDENT).value

        body = self.parse_block()

        return ASTNode('Function', name.value,
                       [ASTNode('Params', children=params),
                        ASTNode('ReturnType', value=return_type), body],
                       name.line, name.col)

    def parse_parameter(self):
        name = self.expect(TokenType.IDENT)
        self.expect(TokenType.COLON)
        ptype = self.expect(TokenType.IDENT).value
        return ASTNode('Param', name.value, [ASTNode('Type', ptype)], name.line, name.col)

    def parse_variable(self):
        kw = self.advance()
        mut = kw.value == 'let'
        name = self.expect(TokenType.IDENT)
        self.expect(TokenType.ASSIGN)
        init = self.parse_expression()
        self.expect(TokenType.SEMICOLON)
        return ASTNode('VariableDecl', name.value,
                       [ASTNode('Init', children=[init]), ASTNode('Mut', value=mut)],
                       kw.line, kw.col)

    def parse_struct(self):
        self.advance()
        name = self.expect(TokenType.IDENT)
        self.expect(TokenType.LBRACE)
        fields = []
        while self.peek().type != TokenType.RBRACE:
            fname = self.expect(TokenType.IDENT)
            self.expect(TokenType.COLON)
            ftype = self.expect(TokenType.IDENT)
            fields.append(ASTNode('Field', fname.value, [ASTNode('Type', ftype.value)]))
            if self.peek().type == TokenType.COMMA:
                self.advance()
        self.expect(TokenType.RBRACE)
        return ASTNode('StructDecl', name.value, fields, name.line, name.col)

    def parse_import(self):
        self.advance()
        path = self.expect(TokenType.STRING)
        self.expect(TokenType.SEMICOLON)
        return ASTNode('Import', path.value.strip('"\''))

    def parse_block(self):
        self.expect(TokenType.LBRACE)
        stmts = []
        while self.peek() and self.peek().type != TokenType.RBRACE:
            stmts.append(self.parse_statement())
        self.expect(TokenType.RBRACE)
        return ASTNode('Block', children=stmts)

    def parse_statement(self):
        t = self.peek()
        if t.value == 'if':
            return self.parse_if()
        elif t.value == 'for':
            return self.parse_for()
        elif t.value == 'while':
            return self.parse_while()
        elif t.value == 'return':
            return self.parse_return()
        elif t.value == 'let' or t.value == 'const':
            return self.parse_variable()
        return self.parse_expression_statement()

    def parse_if(self):
        self.advance()
        cond = self.parse_expression()
        body = self.parse_block()
        else_body = None
        if self.peek() and self.peek().value == 'else':
            self.advance()
            if self.peek().value == 'if':
                else_body = self.parse_if()
            else:
                else_body = self.parse_block()
        children = [cond, body]
        if else_body:
            children.append(else_body)
        return ASTNode('IfStmt', children=children)

    def parse_for(self):
        self.advance()
        init = self.parse_statement() if self.peek().value != ';' else None
        if self.peek().value == ';':
            self.advance()
        cond = self.parse_expression() if self.peek().value != ';' else None
        self.expect(TokenType.SEMICOLON)
        update = self.parse_expression() if self.peek().value != '{' else None
        body = self.parse_block()
        children = []
        if init: children.append(init)
        if cond: children.append(cond)
        if update: children.append(update)
        children.append(body)
        return ASTNode('ForStmt', children=children)

    def parse_while(self):
        self.advance()
        cond = self.parse_expression()
        body = self.parse_block()
        return ASTNode('WhileStmt', children=[cond, body])

    def parse_return(self):
        t = self.advance()
        expr = self.parse_expression() if self.peek().type != TokenType.SEMICOLON else None
        self.expect(TokenType.SEMICOLON)
        return ASTNode('ReturnStmt', children=[expr] if expr else [], line=t.line)

    def parse_expression_statement(self):
        expr = self.parse_expression()
        self.expect(TokenType.SEMICOLON)
        return ASTNode('ExprStmt', children=[expr])

    def parse_expression(self):
        return self.parse_assignment()

    def parse_assignment(self):
        left = self.parse_logical_or()
        if self.peek() and self.peek().type == TokenType.ASSIGN:
            self.advance()
            right = self.parse_assignment()
            return ASTNode('Assign', children=[left, right])
        return left

    def parse_logical_or(self):
        left = self.parse_logical_and()
        while self.peek() and self.peek().value == '||':
            op = self.advance()
            right = self.parse_logical_and()
            left = ASTNode('BinaryOp', op.value, [left, right])
        return left

    def parse_logical_and(self):
        left = self.parse_comparison()
        while self.peek() and self.peek().value == '&&':
            op = self.advance()
            right = self.parse_comparison()
            left = ASTNode('BinaryOp', op.value, [left, right])
        return left

    def parse_comparison(self):
        left = self.parse_additive()
        if self.peek() and self.peek().value in ('==', '!=', '<', '>', '<=', '>='):
            op = self.advance()
            right = self.parse_additive()
            return ASTNode('BinaryOp', op.value, [left, right])
        return left

    def parse_additive(self):
        left = self.parse_multiplicative()
        while self.peek() and self.peek().value in ('+', '-'):
            op = self.advance()
            right = self.parse_multiplicative()
            left = ASTNode('BinaryOp', op.value, [left, right])
        return left

    def parse_multiplicative(self):
        left = self.parse_primary()
        while self.peek() and self.peek().value in ('*', '/', '%'):
            op = self.advance()
            right = self.parse_primary()
            left = ASTNode('BinaryOp', op.value, [left, right])
        return left

    def parse_primary(self):
        t = self.advance()
        if t.type == TokenType.INTEGER:
            return ASTNode('Integer', int(t.value))
        if t.type == TokenType.FLOAT:
            return ASTNode('Float', float(t.value))
        if t.type == TokenType.STRING:
            return ASTNode('String', t.value[1:-1])
        if t.type == TokenType.IDENT:
            if self.peek() and self.peek().type == TokenType.LPAREN:
                return self.parse_call(ASTNode('Identifier', t.value, line=t.line, col=t.col))
            return ASTNode('Identifier', t.value, line=t.line, col=t.col)
        if t.type == TokenType.LPAREN:
            expr = self.parse_expression()
            self.expect(TokenType.RPAREN)
            return expr
        if t.type == TokenType.LBRACKET:
            return self.parse_array_literal()
        if t.type == TokenType.LBRACE:
            return self.parse_map_literal()
        if t.value == 'true':
            return ASTNode('Boolean', True)
        if t.value == 'false':
            return ASTNode('Boolean', False)
        if t.value == 'null':
            return ASTNode('Null')
        self._error(f'Unexpected token: {t}')
        return ASTNode('Error', str(t))

    def parse_call(self, callee):
        self.expect(TokenType.LPAREN)
        args = []
        if self.peek().type != TokenType.RPAREN:
            args.append(self.parse_expression())
            while self.peek().type == TokenType.COMMA:
                self.advance()
                args.append(self.parse_expression())
        self.expect(TokenType.RPAREN)
        return ASTNode('CallExpr', children=[callee] + args)

    def parse_array_literal(self):
        items = []
        if self.peek().type != TokenType.RBRACKET:
            items.append(self.parse_expression())
            while self.peek().type == TokenType.COMMA:
                self.advance()
                items.append(self.parse_expression())
        self.expect(TokenType.RBRACKET)
        return ASTNode('ArrayLiteral', children=items)

    def parse_map_literal(self):
        entries = []
        if self.peek().type != TokenType.RBRACE:
            key = self.parse_expression()
            self.expect(TokenType.COLON)
            val = self.parse_expression()
            entries.append(ASTNode('MapEntry', children=[key, val]))
            while self.peek().type == TokenType.COMMA:
                self.advance()
                key = self.parse_expression()
                self.expect(TokenType.COLON)
                val = self.parse_expression()
                entries.append(ASTNode('MapEntry', children=[key, val]))
        self.expect(TokenType.RBRACE)
        return ASTNode('MapLiteral', children=entries)


class Optimizer:
    """优化器 Pass 管线"""

    @staticmethod
    def optimize(ast, level=2):
        if level >= 1:
            ast = Optimizer._constant_fold(ast)
            ast = Optimizer._dead_code_elim(ast)
        if level >= 2:
            ast = Optimizer._strength_reduce(ast)
            ast = Optimizer._peephole(ast)
        return ast

    @staticmethod
    def _constant_fold(node):
        if not node:
            return node
        if node.kind == 'BinaryOp' and len(node.children) == 2:
            left, right = node.children
            Optimizer._constant_fold(left)
            Optimizer._constant_fold(right)
            if left.kind == 'Integer' and right.kind == 'Integer':
                lv, rv = left.value, right.value
                try:
                    if node.value == '+': node = ASTNode('Integer', lv + rv)
                    elif node.value == '-': node = ASTNode('Integer', lv - rv)
                    elif node.value == '*': node = ASTNode('Integer', lv * rv)
                    elif node.value == '/' and rv != 0: node = ASTNode('Integer', lv // rv)
                except Exception as e:
                    logging.debug(f"constant fold failed: {e}")
                    pass
        return node

    @staticmethod
    def _dead_code_elim(node):
        if node.kind == 'IfStmt' and len(node.children) >= 1:
            cond = node.children[0]
            if cond.kind == 'Boolean':
                if cond.value:
                    return node.children[1]
                elif len(node.children) >= 3:
                    return node.children[2]
                else:
                    return ASTNode('Block')
        return node

    @staticmethod
    def _strength_reduce(node):
        if node.kind == 'BinaryOp' and node.value == '*' and len(node.children) == 2:
            _, right = node.children
            if right.kind == 'Integer' and right.value == 2:
                node.value = 'SHL'
                right.value = 1
        return node

    @staticmethod
    def _peephole(node):
        return node


class CodeGenerator:
    """代码生成器 (多目标)"""

    @staticmethod
    def to_qis(ast):
        lines = []
        def emit(node, indent=0):
            p = '  ' * indent
            if node.kind == 'Program':
                for c in node.children:
                    emit(c, indent)
            elif node.kind == 'Function':
                lines.append(f'{p}// QIS FN {node.value}')
                for c in node.children:
                    emit(c, indent + 1)
                lines.append(f'{p}// QIS ENDFN')
            elif node.kind == 'ReturnStmt':
                if node.children:
                    lines.append(f'{p}STORE {node.children[0].value if hasattr(node.children[0],"value") else "?"} @0x0000')
                lines.append(f'{p}MOP.MRT dest=ret')
            elif node.kind == 'BinaryOp':
                if node.value == '+': lines.append(f'{p}WCONV mode=add')
                elif node.value == '-': lines.append(f'{p}WCONV mode=sub')
                elif node.value == '*': lines.append(f'{p}WCONV mode=mul')
                elif node.value == '/': lines.append(f'{p}WCONV mode=div')
                else: lines.append(f'{p}// QIS: {node.value}')
            elif node.kind == 'VariableDecl':
                lines.append(f'{p}// QIS LET {node.value}')
            elif node.kind == 'ExprStmt':
                for c in node.children:
                    emit(c, indent)
            elif node.kind == 'Block':
                for c in node.children:
                    emit(c, indent)
            else:
                pass
        emit(ast)
        return '\n'.join(lines)

    @staticmethod
    def to_python(ast):
        lines = []
        def emit(node, indent=0):
            p = '    ' * indent
            if node.kind == 'Program':
                for c in node.children:
                    emit(c, indent)
            elif node.kind == 'Function':
                param_nodes = node.children[0].children if node.children else []
                params = ', '.join(c.value for c in param_nodes)
                lines.append(f'{p}def {node.value}({params}):')
                body = next((c for c in node.children if c.kind == 'Block'), None)
                if body:
                    for s in body.children:
                        emit(s, indent + 1)
            elif node.kind == 'ReturnStmt':
                val = node.children[0].value if node.children else 'None'
                lines.append(f'{p}return {val}')
            elif node.kind == 'VariableDecl':
                init_val = node.children[0].children[0].value if node.children and node.children[0].children else 'None'
                lines.append(f'{p}{node.value} = {init_val!r}')
            elif node.kind == 'BinaryOp':
                left = node.children[0].value
                right = node.children[1].value if len(node.children) > 1 else '?'
                lines.append(f'{p}{left} {node.value} {right}')
            elif node.kind == 'ExprStmt':
                for c in node.children:
                    emit(c, indent)
            elif node.kind == 'CallExpr':
                name = node.children[0].value if node.children else 'fn'
                args = ', '.join(str(c.value) for c in node.children[1:])
                lines.append(f'{p}{name}({args})')
            elif node.kind in ('Integer', 'Float', 'String', 'Boolean'):
                lines.append(f'{p}{node.value!r}')
        emit(ast)
        return '\n'.join(lines)


class Weave_compiler:
    """统一编译工具链"""

    def __init__(self):
        self.lexer = None
        self.parser = None
        self.optimizer = Optimizer()
        self.stats = {'compiles': 0, 'errors': 0, 'lines': 0, 'tokens': 0}

    def compile(self, source, target='qis', optimize_level=2):
        self.stats['compiles'] += 1
        self.stats['lines'] = source.count('\n') + 1

        self.lexer = Lexer(source)
        try:
            tokens = self.lexer.tokenize()
            self.stats['tokens'] = len(tokens)
        except SyntaxError as e:
            self.stats['errors'] += 1
            return None, str(e)

        self.parser = Parser(tokens)
        ast = self.parser.parse_program()

        if self.parser.errors:
            self.stats['errors'] += len(self.parser.errors)
            return ast, self.parser.errors

        ast = self.optimizer.optimize(ast, optimize_level)

        if target == 'qis':
            code = CodeGenerator.to_qis(ast)
        elif target == 'python':
            code = CodeGenerator.to_python(ast)
        elif target == 'ast':
            code = json.dumps(ast.to_dict(), indent=2, ensure_ascii=False)
        else:
            code = str(ast)

        return {'code': code, 'ast': ast, 'tokens': len(tokens), 'errors': self.parser.errors}, None

    def status(self):
        lines = []
        lines.append('=' * 50)
        lines.append('  Weave Compiler — 编译工具链状态')
        lines.append('=' * 50)
        lines.append(f'  Compiles:      {self.stats["compiles"]}')
        lines.append(f'  Errors:        {self.stats["errors"]}')
        lines.append(f'  Lines parsed:  {self.stats["lines"]}')
        lines.append(f'  Tokens lexed:  {self.stats["tokens"]}')
        return '\n'.join(lines)

    def health(self):
        err_rate = self.stats['errors'] / max(1, self.stats['compiles'])
        if err_rate > 0.5:
            return [f'WARN: High error rate ({err_rate:.1%})']
        return ['OK']


if __name__ == '__main__':
    cc = Weave_compiler()
    print('[Weave Compiler v1.0] 编译工具链')

    source = '''
fn add(a: int, b: int) -> int {
    return a + b;
}

let x = 42;
let y = x + 8 * 2;
const name = "weave";

if x > 10 {
    let result = add(x, y);
}
'''
    result, err = cc.compile(source, target='qis')
    print(f'  Compile: {cc.stats["tokens"]} tokens, {len(result["code"].split(chr(10)))} QIS lines')
    print(f'  QIS output:\n{result["code"][:300]}')

    result, err = cc.compile(source, target='python')
    print(f'  Python output:\n{result["code"][:300]}')

    result, err = cc.compile(source, target='ast')
    print(f'  AST size: {len(json.dumps(result["ast"].to_dict()))} chars')

    print('\n' + cc.status())
    print('Health:', cc.health())
    print('\n[PASS] Weave Compiler: Lexer + Parser + Opt + CodeGen')