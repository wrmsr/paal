.text
.balign 16
.globl slt
slt:
	hint	#34
	cmp	w0, w1
	cset	w0, lt
	ret
.type slt, @function
.size slt, .-slt
/* end function slt */

.text
.balign 16
.globl sle
sle:
	hint	#34
	cmp	w0, w1
	cset	w0, le
	ret
.type sle, @function
.size sle, .-sle
/* end function sle */

.text
.balign 16
.globl sgt
sgt:
	hint	#34
	cmp	w0, w1
	cset	w0, gt
	ret
.type sgt, @function
.size sgt, .-sgt
/* end function sgt */

.text
.balign 16
.globl sge
sge:
	hint	#34
	cmp	w0, w1
	cset	w0, ge
	ret
.type sge, @function
.size sge, .-sge
/* end function sge */

.text
.balign 16
.globl ult
ult:
	hint	#34
	cmp	w0, w1
	cset	w0, cc
	ret
.type ult, @function
.size ult, .-ult
/* end function ult */

.text
.balign 16
.globl ule
ule:
	hint	#34
	cmp	w0, w1
	cset	w0, ls
	ret
.type ule, @function
.size ule, .-ule
/* end function ule */

.text
.balign 16
.globl ugt
ugt:
	hint	#34
	cmp	w0, w1
	cset	w0, hi
	ret
.type ugt, @function
.size ugt, .-ugt
/* end function ugt */

.text
.balign 16
.globl uge
uge:
	hint	#34
	cmp	w0, w1
	cset	w0, cs
	ret
.type uge, @function
.size uge, .-uge
/* end function uge */

.text
.balign 16
.globl eq
eq:
	hint	#34
	cmp	w0, w1
	cset	w0, eq
	ret
.type eq, @function
.size eq, .-eq
/* end function eq */

.text
.balign 16
.globl ne
ne:
	hint	#34
	cmp	w0, w1
	cset	w0, ne
	ret
.type ne, @function
.size ne, .-ne
/* end function ne */

.section .note.GNU-stack,"",@progbits
