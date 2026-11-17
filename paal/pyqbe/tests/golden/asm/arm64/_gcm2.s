.text
.balign 16
gcm_test:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	add	w1, w0, #1
	mov	w0, #0
.L2:
	add	w0, w0, w1
	cmp	w0, #10
	blt	.L2
	mov	w1, #2
	mul	w0, w0, w1
	ldp	x29, x30, [sp], 16
	ret
.type gcm_test, @function
.size gcm_test, .-gcm_test
/* end function gcm_test */

.text
.balign 16
gcm_test2:
	hint	#34
	stp	x29, x30, [sp, -16]!
	mov	x29, sp
	mov	w3, #0
	mov	w2, #1
	mov	w1, #0
.L7:
	cbz	w0, .L12
	cbz	w2, .L11
	add	w1, w1, #1
	mov	w2, #0
.L11:
	add	w3, w3, w1
	b	.L7
.L12:
	ldp	x29, x30, [sp], 16
	ret
.type gcm_test2, @function
.size gcm_test2, .-gcm_test2
/* end function gcm_test2 */

.section .note.GNU-stack,"",@progbits
