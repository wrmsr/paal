.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	x0, #16
	sub	sp, sp, x0
	mov	x0, #0
	add	x1, sp, x0
	mov	x0, #9223372036854775807
	str	x0, [x1]
	mov	x7, #8
	mov	x6, #7
	mov	x5, #6
	mov	x4, #5
	mov	x3, #4
	mov	x2, #3
	mov	x1, #2
	mov	x0, #1
	bl	myfunc
	mov	x0, #16
	add	sp, sp, x0
	mov	w0, #0
	ldp	x29, x30, [sp], 16
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
