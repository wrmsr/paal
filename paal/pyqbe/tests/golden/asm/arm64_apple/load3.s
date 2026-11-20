.text
.balign 4
_rand:
	hint	#34
	movz	w0, #0
	ret
/* end function rand */

.text
.balign 4
_chk:
	hint	#34
	cmp	w0, #1
	cset	w0, eq
	cmp	w1, #0
	cset	w1, eq
	and	w0, w0, w1
	eor	w0, w0, #1
	ret
/* end function chk */

.text
.balign 4
.globl _main
_main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	mov	w0, #1
	str	w0, [x29, 24]
	str	wzr, [x29, 28]
	bl	_rand
	movz	w1, #0
	mov	w0, #1
	bl	_chk
	ldp	x29, x30, [sp], 32
	ret
/* end function main */

