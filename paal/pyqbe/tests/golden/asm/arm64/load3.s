.text
.balign 16
rand:
	hint	#34
	movz	w0, #0
	ret
.type rand, @function
.size rand, .-rand
/* end function rand */

.text
.balign 16
chk:
	hint	#34
	cmp	w0, #1
	cset	w0, eq
	cmp	w1, #0
	cset	w1, eq
	and	w0, w0, w1
	eor	w0, w0, #1
	ret
.type chk, @function
.size chk, .-chk
/* end function chk */

.text
.balign 16
.globl main
main:
	hint	#34
	stp	x29, x30, [sp, -32]!
	mov	x29, sp
	mov	w0, #1
	str	w0, [x29, 24]
	str	wzr, [x29, 28]
	bl	rand
	movz	w1, #0
	mov	w0, #1
	bl	chk
	ldp	x29, x30, [sp], 32
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
