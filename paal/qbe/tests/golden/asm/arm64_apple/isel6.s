.text
.balign 4
.globl _main
_main:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	sub	sp, sp, #16
	add	x1, sp, #0
	mov	x0, #9223372036854775807
	str	x0, [x1]
	mov	x7, #8
	mov	x6, #7
	mov	x5, #6
	movz	x4, #5
	mov	x3, #4
	mov	x2, #3
	mov	x1, #2
	mov	x0, #1
	bl	_myfunc
	add	sp, sp, #16
	movz	w0, #0
	ldp	x29, x30, [sp], 16
	ret
/* end function main */

