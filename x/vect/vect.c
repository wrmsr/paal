#include "all.h"

/* A deliberately small loop vectorizer (proof of concept).
 *
 * It handles one shape only: an innermost loop made of a
 * single basic block that jumps back to itself, i.e. a
 * rotated (bottom-tested) counted loop:
 *
 *   @L
 *       %i =l phi @P %i0, @L %i1
 *       ... straight-line body ...
 *       %i1 =l add %i, 1
 *       %c =w csltl %i1, %n
 *       jnz %c, @L, @E
 *
 * and rewrites it into
 *
 *   @P -> @G      guard: enough iterations? arrays disjoint?
 *   @G -> @VP,@L
 *   @VP           splats, vector trip count
 *   @V            the widened loop, VF iterations per trip
 *   @M            horizontal reductions, resume values
 *   @L            the original loop, now the scalar remainder
 *
 * The scalar loop is kept untouched and always runs at least
 * one iteration after the vector loop.  This costs up to VF
 * scalar iterations but means that values live out of the
 * loop need no fixing at all: they are still defined by @L.
 *
 * Legality is decided by classifying every phi and every
 * instruction of the block:
 *
 *   phis          induction (x' = x + const) or reduction
 *                 (x' = x op y, x unused otherwise)
 *   affine ints   functions of the inductions with a constant
 *                 per-iteration step; kept scalar (addresses)
 *   loads/stores  the address must be affine with a step equal
 *                 to the element size (consecutive access)
 *   arithmetic    must have a vector equivalent and operands
 *                 that are vectors, reductions or invariants
 *
 * anything else (calls, other branches, narrow loads, ...)
 * rejects the loop.  Memory dependences are not analyzed
 * statically; instead the guard checks at run time that
 * every store is either at the exact same address as, or at
 * least one vector away from, every other access.
 */

int vecon = 1;   /* run the pass */
int vecfast = 0; /* allow reassociating fp reductions */

enum {
	XOut, /* defined outside of the loop */
	XPhi, /* phi of the loop */
	XIns, /* instruction of the loop */
};

enum {
	KSkip = 1, /* nop, exit compare */
	KScal,     /* affine in the inductions; stays scalar */
	KIvn,      /* induction increment */
	KLoad,
	KStore,
	KVec,      /* widened arithmetic */
};

enum {
	NPi = 16,   /* max phis */
	NChk = 12,  /* max runtime overlap checks */
	NSplat = 16,
};

typedef struct Pi Pi;
typedef struct Ii Ii;

struct Pi {
	Phi *p;
	int isiv;
	int64_t step; /* induction step */
	int redop;    /* reduction scalar op */
	Ref init;     /* value on loop entry */
	Ref next;     /* value on the back-edge */
	Ref vphi;     /* phi in the vector loop */
	Ref vnext;
};

struct Ii {
	char kind;
	char aff;     /* 0: unknown, 1: affine, 2: not affine */
	int64_t step;
	Ref v;        /* translation in the vector loop */
	Ref v0;       /* value at the first iteration */
};

static Fn *fn;
static Blk *L, *G, *VP, *V, *M;
static int *where, *idx, ntmp0;
static Pi pi[NPi];
static int npi;
static Ii *ii;
static int VF;
static struct { Ref r; int k; Ref v; } spl[NSplat];
static int nspl;
static char *why;

static int
whr(Ref r)
{
	switch (rtype(r)) {
	case RCon:
		return XOut;
	case RTmp:
		if (r.val < Tmp0)
			return -1;
		if ((int)r.val >= ntmp0)
			return XOut;
		return where[r.val];
	default:
		return -1;
	}
}

/* is r an integer whose value changes by a constant
 * amount (*st) from one iteration to the next?  this
 * is a tiny stand-in for scalar evolution */
static int
affine(Ref r, int64_t *st)
{
	int64_t s0, s1, c;
	Ins *i;
	Ii *x;

	*st = 0;
	switch (whr(r)) {
	default:
		return 0;
	case XOut:
		return 1;
	case XPhi:
		if (!pi[idx[r.val]].isiv)
			return 0;
		*st = pi[idx[r.val]].step;
		return 1;
	case XIns:
		break;
	}
	x = &ii[idx[r.val]];
	if (x->aff) {
		*st = x->step;
		return x->aff == 1;
	}
	x->aff = 2;
	i = &L->ins[idx[r.val]];
	if (i->cls != Kl)
		return 0;
	switch (i->op) {
	default:
		return 0;
	case Oadd:
	case Osub:
		if (!affine(i->arg[0], &s0)
		|| !affine(i->arg[1], &s1))
			return 0;
		*st = i->op == Oadd ? s0 + s1 : s0 - s1;
		break;
	case Omul:
		if (!affine(i->arg[0], &s0)
		|| !affine(i->arg[1], &s1))
			return 0;
		if (isconbits(fn, i->arg[1], &c))
			*st = s0 * c;
		else if (isconbits(fn, i->arg[0], &c))
			*st = s1 * c;
		else if (s0 || s1)
			return 0;
		break;
	case Oshl:
		if (!affine(i->arg[0], &s0)
		|| !isconbits(fn, i->arg[1], &c)
		|| c < 0 || c > 62)
			return 0;
		*st = s0 * ((int64_t)1 << c);
		break;
	case Ocopy:
		if (!affine(i->arg[0], &s0))
			return 0;
		*st = s0;
		break;
	}
	x->aff = 1;
	x->step = *st;
	return 1;
}

/* the vector instruction for a scalar one; a real
 * implementation would ask the target */
static int
vecop(int op, int k)
{
	if (k == Kl)
		switch (op) {
		case Oadd: return Ovaddl;
		case Osub: return Ovsubl;
		case Oand: return Ovand;
		case Oor:  return Ovor;
		case Oxor: return Ovxor;
		}
	if (k == Kd)
		switch (op) {
		case Oadd: return Ovaddd;
		case Osub: return Ovsubd;
		case Omul: return Ovmuld;
		case Odiv: return Ovdivd;
		}
	return 0;
}

static int
redvop(int op, int k)
{
	if (k == Kl)
		switch (op) {
		case Oadd: return Ovredaddl;
		case Oand: return Ovredandl;
		case Oor:  return Ovredorl;
		case Oxor: return Ovredxorl;
		}
	if (k == Kd && op == Oadd && vecfast)
		return Ovredaddd;
	return 0;
}

/* can r be an operand of class k of the widened
 * instruction i? */
static int
vecarg(Ref r, int k, Ins *i)
{
	Con *c;
	Pi *p;
	Ii *x;

	if (req(r, R))
		return 1;
	switch (whr(r)) {
	default:
		return 0;
	case XOut:
		/* invariant, will be broadcast */
		if (rtype(r) == RCon) {
			c = &fn->con[r.val];
			return c->type == CBits;
		}
		return 1;
	case XPhi:
		/* only as the accumulator of
		 * its own reduction */
		p = &pi[idx[r.val]];
		return !p->isiv && p->p->cls == k
			&& req(p->next, i->to);
	case XIns:
		x = &ii[idx[r.val]];
		if (x->kind != KLoad && x->kind != KVec)
			return 0;
		return L->ins[idx[r.val]].cls == k;
	}
}

static int
phis(void)
{
	Phi *p;
	Pi *q;
	Ins *i;
	Tmp *t;
	Use *u;
	int64_t c;
	int n, a;

	npi = 0;
	for (p=L->phi; p; p=p->link) {
		if (npi == NPi || p->narg != 2)
			return 0;
		a = p->blk[0] == L ? 0 : 1;
		if (p->blk[a] != L)
			return 0;
		q = &pi[npi];
		memset(q, 0, sizeof *q);
		q->p = p;
		q->next = p->arg[a];
		q->init = p->arg[!a];
		where[p->to.val] = XPhi;
		idx[p->to.val] = npi++;
	}
	for (n=0; n<npi; n++) {
		q = &pi[n];
		p = q->p;
		if (whr(q->next) != XIns)
			return 0;
		i = &L->ins[idx[q->next.val]];
		if (p->cls == Kl && i->cls == Kl && i->op == Oadd) {
			if (req(i->arg[0], p->to))
			if (isconbits(fn, i->arg[1], &c))
				q->isiv = 1;
			if (req(i->arg[1], p->to))
			if (isconbits(fn, i->arg[0], &c))
				q->isiv = 1;
			if (q->isiv) {
				q->step = c;
				continue;
			}
		}
		/* reduction: the accumulator may only feed
		 * its own update, and the update may only
		 * feed the phi (and code after the loop) */
		if (i->cls != p->cls || !redvop(i->op, p->cls))
			return 0;
		if (req(i->arg[0], p->to) == req(i->arg[1], p->to))
			return 0;
		t = &fn->tmp[p->to.val];
		for (a=0, u=t->use; u<&t->use[t->nuse]; u++)
			a += u->bid == L->id;
		if (a != 1)
			return 0;
		t = &fn->tmp[q->next.val];
		for (u=t->use; u<&t->use[t->nuse]; u++)
			if (u->bid == L->id)
			if (u->type != UPhi || u->u.phi != p)
				return 0;
		q->redop = i->op;
	}
	return 1;
}

static void
add(Blk *b, int op, int k, Ref to, Ref a0, Ref a1)
{
	Ins i;

	i = (Ins){.op = op, .cls = k, .to = to, .arg = {a0, a1}};
	addins(&b->ins, &b->nins, &i);
}

static Ref
ins(Blk *b, int op, int k, Ref a0, Ref a1)
{
	Ins i;
	Ref t;

	/* gvn already ran, so fold the obvious here */
	if (op == Oadd && req(a0, CON_Z))
		return a1;
	if ((op == Oadd || op == Osub) && req(a1, CON_Z))
		return a0;
	i = (Ins){.op = op, .cls = k, .to = TMP(Tmp0), .arg = {a0, a1}};
	t = foldref(fn, &i);
	if (!req(t, R))
		return t;
	t = newtmp("vec", k, fn);
	add(b, op, k, t, a0, a1);
	return t;
}

/* materialize in G the value an affine expression
 * has during the first iteration of the loop */
static Ref
first(Ref r)
{
	Ins i;
	Ii *x;
	Ref a0, a1;

	switch (whr(r)) {
	case XPhi:
		return pi[idx[r.val]].init;
	case XIns:
		break;
	default:
		return r;
	}
	x = &ii[idx[r.val]];
	if (req(x->v0, R)) {
		i = L->ins[idx[r.val]];
		a0 = first(i.arg[0]);
		a1 = first(i.arg[1]);
		x->v0 = ins(G, i.op, i.cls, a0, a1);
	}
	return x->v0;
}

/* scalar operand in the vector loop */
static Ref
smap(Ref r)
{
	switch (whr(r)) {
	case XPhi:
		return pi[idx[r.val]].vphi;
	case XIns:
		assert(!req(ii[idx[r.val]].v, R));
		return ii[idx[r.val]].v;
	default:
		return r;
	}
}

/* vector operand in the vector loop */
static Ref
vmap(Ref r, int k)
{
	int n;

	if (req(r, R))
		return R;
	switch (whr(r)) {
	case XPhi:
	case XIns:
		return smap(r);
	}
	for (n=0; n<nspl; n++)
		if (req(spl[n].r, r) && spl[n].k == k)
			return spl[n].v;
	n = nspl++;
	spl[n].r = r;
	spl[n].k = k;
	spl[n].v = ins(VP, k == Kl ? Ovsplatl : Ovsplatd, Kv, r, R);
	return spl[n].v;
}

static Phi *
mkphi(Blk *b, Ref to, int k, int narg)
{
	Phi *p;

	p = alloc(sizeof *p);
	p->to = to;
	p->cls = k;
	p->narg = narg;
	p->arg = vnew(narg, sizeof p->arg[0], PFn);
	p->blk = vnew(narg, sizeof p->blk[0], PFn);
	p->link = b->phi;
	b->phi = p;
	return p;
}

static Blk *
mkblk(char *sfx)
{
	Blk *b;

	b = newblk();
	b->name = strf(PFn, "%s.%s", L->name, sfx);
	b->loop = L->loop;
	return b;
}

static int
loop(void)
{
	struct { Ref s, a; } chk[NChk];
	Ref bound, rem, g, t, d, nvec, vc, cur;
	Blk *P, **pb;
	Ins *i, *ci;
	Phi *p, *vp;
	Pi *q, *ctrl;
	Ii *x;
	int64_t st;
	int n, m, k, cc, op, nchk, nmem, nsplat, W;
	uint a;

	/* 1. shape of the loop */
	why = "not a single-block counted loop";
	if (L == fn->start || L->npred != 2)
		return 0;
	if (L->jmp.type != Jjnz || (L->s1 == L) == (L->s2 == L))
		return 0;
	P = L->pred[L->pred[0] == L];
	if (P == L)
		return 0;

	/* 2. phis: inductions and reductions */
	why = "phi is neither an induction nor a reduction";
	for (n=0; n<(int)L->nins; n++) {
		i = &L->ins[n];
		if (rtype(i->to) == RTmp && !req(i->to, R)) {
			where[i->to.val] = XIns;
			idx[i->to.val] = n;
		}
	}
	if (!phis())
		return 0;

	/* 3. exit test: continue while (iv+1) < bound */
	why = "exit test is not iv+1 <, <u or != invariant";
	if (whr(L->jmp.arg) != XIns)
		return 0;
	if (fn->tmp[L->jmp.arg.val].nuse != 1)
		return 0;
	ci = &L->ins[idx[L->jmp.arg.val]];
	if (!iscmp(ci->op, &k, &cc) || k != Kl)
		return 0;
	op = ci->op;
	if (L->s2 == L)
		op = cmpwlneg(op);
	iscmp(op, &k, &cc);
	ctrl = 0;
	bound = R;
	for (n=0; n<npi; n++) {
		q = &pi[n];
		if (!q->isiv)
			continue;
		if (req(q->next, ci->arg[0])) {
			ctrl = q;
			bound = ci->arg[1];
		}
		else if (req(q->next, ci->arg[1])) {
			ctrl = q;
			bound = ci->arg[0];
			cc = cmpop(cc);
		}
	}
	if (!ctrl || ctrl->step != 1 || whr(bound) != XOut)
		return 0;
	if (cc != Cislt && cc != Ciult && cc != Cine)
		return 0;

	/* 4. classify the body */
	nmem = 0;
	nsplat = 0;
	for (n=0; n<(int)L->nins; n++) {
		i = &L->ins[n];
		x = &ii[n];
		if (i->op == Onop || i->op == Odbgloc || i == ci) {
			x->kind = KSkip;
			continue;
		}
		if (isstore(i->op)) {
			why = "store is not a consecutive l/d store";
			k = i->op == Ostored ? Kd : Kl;
			if (i->op != Ostored && i->op != Ostorel)
				return 0;
			if (!affine(i->arg[1], &st) || st != 8)
				return 0;
			if (!vecarg(i->arg[0], k, i))
				return 0;
			nsplat += whr(i->arg[0]) == XOut;
			x->kind = KStore;
			nmem++;
			continue;
		}
		if (isload(i->op)) {
			why = "load is not a consecutive l/d load";
			if (i->op != Oload)
				return 0;
			if (i->cls != Kl && i->cls != Kd)
				return 0;
			if (!affine(i->arg[0], &st) || st != 8)
				return 0;
			x->kind = KLoad;
			nmem++;
			continue;
		}
		why = "instruction has no result";
		if (whr(i->to) != XIns)
			return 0;
		if (affine(i->to, &st)) {
			x->kind = KScal;
			for (m=0; m<npi; m++)
				if (req(pi[m].next, i->to))
					x->kind = KIvn;
			continue;
		}
		why = "operation or operand cannot be widened";
		if (!vecop(i->op, i->cls))
			return 0;
		if (!vecarg(i->arg[0], i->cls, i)
		|| !vecarg(i->arg[1], i->cls, i))
			return 0;
		nsplat += whr(i->arg[0]) == XOut;
		nsplat += whr(i->arg[1]) == XOut;
		x->kind = KVec;
	}
	why = "no memory access to widen";
	if (nmem == 0)
		return 0;
	why = "too many invariants";
	if (nsplat > NSplat)
		return 0;

	/* 5. memory dependences; every (store, other
	 * access) pair with different address values
	 * gets a runtime distance check */
	why = "too many runtime checks";
	nchk = 0;
	for (n=0; n<(int)L->nins; n++) {
		if (ii[n].kind != KStore)
			continue;
		for (m=0; m<(int)L->nins; m++) {
			if (m == n)
				continue;
			if (ii[m].kind == KStore) {
				if (m < n)
					continue;
				t = L->ins[m].arg[1];
			}
			else if (ii[m].kind == KLoad)
				t = L->ins[m].arg[0];
			else
				continue;
			d = L->ins[n].arg[1];
			if (req(d, t))
				continue;
			for (k=0; k<nchk; k++)
				if (req(chk[k].s, d) && req(chk[k].a, t))
					break;
			if (k < nchk)
				continue;
			if (nchk == NChk)
				return 0;
			chk[nchk].s = d;
			chk[nchk].a = t;
			nchk++;
		}
	}

	/* the loop can be vectorized, build the new blocks */
	W = T.vbytes;
	G = mkblk("vguard");
	VP = mkblk("vpre");
	V = mkblk("vloop");
	M = mkblk("vmid");
	V->loop = L->loop * 10;
	nspl = 0;

	/* guard block */
	rem = ins(G, Osub, Kl, bound, ctrl->init);
	g = ins(G, Ocsgtl, Kw, rem, getcon(VF, fn));
	if (cc == Ciult) {
		t = ins(G, Ocultl, Kw, ctrl->init, bound);
		g = ins(G, Oand, Kw, g, t);
	}
	for (k=0; k<nchk; k++) {
		/* ok if |s - a| >= W */
		d = ins(G, Osub, Kl, first(chk[k].s), first(chk[k].a));
		d = ins(G, Oadd, Kl, d, getcon(W-1, fn));
		t = ins(G, Ocugel, Kw, d, getcon(2*W-1, fn));
		g = ins(G, Oand, Kw, g, t);
	}
	G->jmp.type = Jjnz;
	G->jmp.arg = g;
	G->s1 = VP;
	G->s2 = L;

	/* vector preheader; leave 1..VF iterations
	 * to the scalar loop */
	t = ins(VP, Osub, Kl, rem, getcon(1, fn));
	t = ins(VP, Oand, Kl, t, getcon(-VF, fn));
	nvec = ins(VP, Oadd, Kl, ctrl->init, t);
	VP->jmp.type = Jjmp;
	VP->s1 = V;

	/* vector loop */
	for (n=0; n<npi; n++) {
		q = &pi[n];
		k = q->isiv ? Kl : Kv;
		q->vphi = newtmp("vec", k, fn);
	}
	for (n=0; n<(int)L->nins; n++) {
		i = &L->ins[n];
		x = &ii[n];
		switch (x->kind) {
		case KSkip:
			break;
		case KScal:
			x->v = ins(V, i->op, i->cls,
				smap(i->arg[0]), smap(i->arg[1]));
			break;
		case KIvn:
			for (m=0; !req(pi[m].next, i->to); m++)
				;
			q = &pi[m];
			x->v = ins(V, Oadd, Kl, q->vphi,
				getcon(q->step * VF, fn));
			break;
		case KLoad:
			x->v = ins(V, Ovload, Kv, smap(i->arg[0]), R);
			break;
		case KStore:
			k = i->op == Ostored ? Kd : Kl;
			add(V, Ovstore, Kw, R,
				vmap(i->arg[0], k), smap(i->arg[1]));
			break;
		case KVec:
			x->v = ins(V, vecop(i->op, i->cls), Kv,
				vmap(i->arg[0], i->cls),
				vmap(i->arg[1], i->cls));
			break;
		default:
			die("unreachable");
		}
	}
	vc = ins(V, Ocnel, Kw, smap(ctrl->next), nvec);
	V->jmp.type = Jjnz;
	V->jmp.arg = vc;
	V->s1 = V;
	V->s2 = M;
	for (n=npi-1; n>=0; n--) {
		q = &pi[n];
		q->vnext = smap(q->next);
		vp = mkphi(V, q->vphi, q->isiv ? Kl : Kv, 2);
		vp->blk[0] = VP;
		vp->blk[1] = V;
		vp->arg[1] = q->vnext;
		if (q->isiv)
			vp->arg[0] = q->init;
		else {
			/* start from the identity of the
			 * reduction, the initial value is
			 * folded in after the loop */
			st = q->redop == Oand ? -1 : 0;
			vp->arg[0] = vmap(getcon(st, fn), q->p->cls);
		}
	}

	/* middle block: values to resume the scalar loop */
	M->jmp.type = Jjmp;
	M->s1 = L;
	for (n=0; n<npi; n++) {
		q = &pi[n];
		p = q->p;
		cur = q->vnext;
		if (!q->isiv) {
			k = p->cls;
			t = ins(M, redvop(q->redop, k), k, cur, R);
			cur = ins(M, q->redop, k, q->init, t);
		}
		a = p->blk[0] == L ? 0 : 1;
		vp = alloc(sizeof *vp);
		*vp = *p;
		p->narg = 3;
		p->arg = vnew(3, sizeof p->arg[0], PFn);
		p->blk = vnew(3, sizeof p->blk[0], PFn);
		p->blk[0] = G;
		p->arg[0] = q->init;
		p->blk[1] = M;
		p->arg[1] = cur;
		p->blk[2] = L;
		p->arg[2] = vp->arg[a];
	}

	/* stitch the cfg */
	if (P->s1 == L)
		P->s1 = G;
	if (P->s2 == L)
		P->s2 = G;
	for (pb=&fn->start; *pb!=L; pb=&(*pb)->link)
		;
	*pb = G;
	G->link = VP;
	VP->link = V;
	V->link = M;
	M->link = L;
	fn->nblk += 4;

	if (debug['V'])
		fprintf(stderr,
			"vect: @%s vectorized, VF=%d, "
			"%d runtime check(s), %d splat(s)\n",
			L->name, VF, nchk, nspl);
	return 1;
}

void
vect(Fn *f)
{
	Blk *b;
	Phi *p;
	Ins *i;
	int n;

	if (!T.vbytes)
		return;
	fn = f;
	VF = T.vbytes / 8;
	ntmp0 = fn->ntmp;
	where = alloc(ntmp0 * sizeof where[0]);
	idx = alloc(ntmp0 * sizeof idx[0]);
	for (n=0; n<ntmp0; n++)
		where[n] = XOut;

	for (b=fn->start; b; b=b->link) {
		if (b->s1 != b && b->s2 != b) {
			/* header of a multi-block loop? */
			for (n=0; n<(int)b->npred; n++)
				if (b->pred[n]->id >= b->id)
					break;
			if (n < (int)b->npred && debug['V'])
				fprintf(stderr,
					"vect: @%s not vectorized: "
					"loop has several blocks "
					"(control flow in the body)\n",
					b->name);
			continue;
		}
		L = b;
		ii = alloc((L->nins+1) * sizeof ii[0]);
		why = "";
		if (!loop() && debug['V'])
			fprintf(stderr,
				"vect: @%s not vectorized: %s\n",
				L->name, why);
		/* reset the maps for the next loop */
		for (p=L->phi; p; p=p->link)
			where[p->to.val] = XOut;
		for (i=L->ins; i<&L->ins[L->nins]; i++)
			if (rtype(i->to) == RTmp)
			if ((int)i->to.val < ntmp0)
				where[i->to.val] = XOut;
	}

	if (debug['V']) {
		fprintf(stderr, "\n> After vectorization:\n");
		printfn(fn, stderr);
	}
}
